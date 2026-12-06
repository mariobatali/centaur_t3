"""
Local Multimodal System-1 Decision Engine (Ollama gemma4:12b, $0 API cost)
==========================================================================
Open-weight local multimodal System-1 decision gate:
executes single-token forward passes (`max_tokens=1`, `temperature=0.0`,
`logprobs=True`, `reasoning_effort="none"`) on Ollama `gemma4:12b` (native text,
vision, audio, 256K context) to return calibrated probabilities & expected scores.

Primitives:
  - Noul   : calibrated binary Yes/No probability P(True)
  - Choice : calibrated multi-class distribution over options
  - Score  : continuous expected-value 1..5 rubric score + entropy confidence

A decision requires an unambiguous emitted label with matching token evidence.
On abstention, JSON contains abstained=true, null decision fields and confidence
0.0. Any abstention closes the Hindsight gate and makes the CLI exit 3.
Completed decisions (including a negative gate result) exit 0.

Examples:
  # Quick text Noul check
  python sys1.py --state "round 4: shipped Eclipse boss" --noul "Is this a verified milestone?"

  # Multimodal vision taste gate on a screenshot
  python sys1.py --image screenshot.png --noul "Is the primary CTA clearly legible?"

  # Built-in AMS Hindsight admission gate (anti-superstitious learning)
  python sys1.py --preset hindsight-gate --state "Maybe try bumping glow radius to 12?"
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import mimetypes
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Noul:
    question: str
    threshold: float = 0.5


@dataclass
class Choice:
    options: list[str]
    question: str = "Select the single best category."


@dataclass
class Score:
    question: str
    rubric: str = (
        "1 = Completely fails or contradicts the requirement\n"
        "2 = Major issues or missing key elements\n"
        "3 = Partially acceptable\n"
        "4 = Good quality with minor flaws\n"
        "5 = Exemplary and exact"
    )


Primitive = Noul | Choice | Score


class LocalDecisionEngine:
    """Single-token logprob System-1 engine backed by local Ollama (gemma4:12b)."""

    def __init__(
        self,
        model: str = "gemma4:12b",
        base_url: str = "http://127.0.0.1:11434/v1",
        api_key: str = "ollama",
        max_workers: int = 4,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.max_workers = max_workers

    @staticmethod
    def _encode_image(path: str | Path) -> dict[str, Any]:
        p = Path(path)
        mime, _ = mimetypes.guess_type(p.name)
        mime = mime or "image/png"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}

    @staticmethod
    def _encode_audio(path: str | Path) -> dict[str, Any]:
        p = Path(path)
        fmt = p.suffix.lstrip(".").lower() or "wav"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return {"type": "input_audio", "input_audio": {"data": b64, "format": fmt}}

    def _single_token_logprobs(
        self,
        system_prompt: str,
        user_text: str,
        images: list[str | Path] | None = None,
        audios: list[str | Path] | None = None,
        top_logprobs: int = 15,
    ) -> tuple[str, list[dict[str, Any]], float]:
        if images or audios:
            content: Any = [{"type": "text", "text": user_text}]
            for img in images or []:
                content.append(self._encode_image(img))
            for aud in audios or []:
                content.append(self._encode_audio(aud))
        else:
            content = user_text

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            "max_tokens": 1,
            "temperature": 0.0,
            "logprobs": True,
            "top_logprobs": top_logprobs,
            # Critical for Gemma 4 / thinking models: skip <|channel> thinking tokens
            # so token 0 is the calibrated decision token itself.
            "reasoning_effort": "none",
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency_ms = (time.perf_counter() - t0) * 1000.0

        choice = data["choices"][0]
        text = (choice["message"].get("content") or "").strip()
        lp_content = (choice.get("logprobs") or {}).get("content") or []
        top = lp_content[0].get("top_logprobs", []) if lp_content else []
        return text, top, latency_ms

    @staticmethod
    def _extract_probs(
        top_lp: list[dict[str, Any]],
        target_map: dict[str, list[str]],
        output_text: str,
    ) -> dict[str, float] | None:
        """Require evidence for the emitted token and at least half the mass on supported labels."""
        emitted = output_text.strip().upper()
        labels = [label for label, aliases in target_map.items() if emitted in aliases]
        if len(labels) != 1:
            return None
        raw = {label: 0.0 for label in target_map}
        emitted_supported = False
        for entry in top_lp or []:
            token = (entry.get("token") or "").strip().upper()
            lp = entry.get("logprob")
            if isinstance(lp, bool) or not isinstance(lp, (int, float)) or not math.isfinite(lp) or lp > 0:
                continue
            prob = math.exp(lp)
            if token == emitted and prob > 0:
                emitted_supported = True
            for label, aliases in target_map.items():
                if token in aliases:
                    raw[label] += prob
        total = sum(raw.values())
        if not emitted_supported or total < 0.5:
            return None
        return {label: weight / total for label, weight in raw.items()}

    def evaluate(
        self,
        questions: dict[str, Primitive],
        state: str | dict[str, Any] = "",
        images: list[str | Path] | None = None,
        audios: list[str | Path] | None = None,
    ) -> dict[str, Any]:
        state_str = json.dumps(state, indent=2, ensure_ascii=False) if not isinstance(state, str) else state

        def abstention(kind: str, ms: float, **fields: Any) -> dict[str, Any]:
            return {"type": kind, "abstained": True, "confidence": 0.0, "latency_ms": round(ms, 1), **fields}

        def run_one(item: tuple[str, Primitive]) -> tuple[str, dict[str, Any]]:
            key, q = item
            if isinstance(q, Noul):
                sys_p = "System 1 binary classifier. Respond with ONLY one letter: Y or N."
                usr_p = f"STATE:\n{state_str}\n\nQUESTION: {q.question}\nAnswer (Y or N):" if state_str else f"QUESTION: {q.question}\nAnswer (Y or N):"
                txt, lp, ms = self._single_token_logprobs(sys_p, usr_p, images=images, audios=audios)
                dist = self._extract_probs(lp, {"True": ["Y", "YES", "TRUE", "1"], "False": ["N", "NO", "FALSE", "0"]}, txt)
                if dist is None:
                    return key, abstention("noul", ms, value=None, probability_true=None)
                p_true = dist["True"]
                val = p_true >= q.threshold
                return key, {
                    "type": "noul",
                    "abstained": False,
                    "value": val,
                    "probability_true": round(p_true, 4),
                    "confidence": round(p_true if val else dist["False"], 4),
                    "latency_ms": round(ms, 1),
                }
            if isinstance(q, Choice):
                letters = [chr(ord("A") + i) for i in range(len(q.options))]
                opts = "\n".join(f"{l}) {o}" for l, o in zip(letters, q.options))
                sys_p = f"System 1 classifier. Respond with ONLY one capital letter ({', '.join(letters)})."
                usr_p = f"STATE:\n{state_str}\n\nQUESTION: {q.question}\nOPTIONS:\n{opts}\nLetter:"
                txt, lp, ms = self._single_token_logprobs(sys_p, usr_p, images=images, audios=audios)
                tmap = {o: [l, f"{l})", o.upper()] for l, o in zip(letters, q.options)}
                dist = self._extract_probs(lp, tmap, txt)
                if dist is None:
                    return key, abstention("choice", ms, value=None, distribution={})
                best_k, best_p = max(dist.items(), key=lambda kv: kv[1])
                return key, {
                    "type": "choice",
                    "abstained": False,
                    "value": best_k,
                    "confidence": round(best_p, 4),
                    "distribution": {k: round(v, 4) for k, v in dist.items()},
                    "latency_ms": round(ms, 1),
                }
            if isinstance(q, Score):
                sys_p = "System 1 rubric grader. Respond with ONLY one digit: 1, 2, 3, 4, or 5."
                usr_p = f"STATE:\n{state_str}\n\nCRITERION: {q.question}\nRUBRIC:\n{q.rubric}\nDigit (1-5):"
                txt, lp, ms = self._single_token_logprobs(sys_p, usr_p, images=images, audios=audios)
                tmap = {str(d): [str(d)] for d in range(1, 6)}
                probs = self._extract_probs(lp, tmap, txt)
                if probs is None:
                    return key, abstention("score", ms, raw_score=None, normalized_score=None, distribution={})
                dist = {int(k): v for k, v in probs.items()}
                raw = sum(d * p for d, p in dist.items())
                norm = (raw - 1.0) / 4.0
                ent = -sum(p * math.log(p + 1e-12) for p in dist.values() if p > 0)
                conf = max(0.0, min(1.0, 1.0 - ent / math.log(5.0)))
                return key, {
                    "type": "score",
                    "abstained": False,
                    "raw_score": round(raw, 4),
                    "normalized_score": round(norm, 4),
                    "confidence": round(conf, 4),
                    "distribution": {d: round(p, 4) for d, p in dist.items()},
                    "latency_ms": round(ms, 1),
                }
            raise TypeError(f"Unsupported primitive: {type(q)}")

        t0 = time.perf_counter()
        answers: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, len(questions)))) as pool:
            for k, ans in pool.map(run_one, questions.items()):
                answers[k] = ans
        return {
            "model": self.model,
            "total_latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "answers": answers,
        }


HINDSIGHT_GATE_QUESTIONS: dict[str, Primitive] = {
    "is_verified_or_durable": Noul("Is this a verified milestone, landed decision, post-judge lesson, or durable taste preference (not a speculative guess)?"),
    "contains_secret_or_raw_dump": Noul("Does this contain credentials, API keys, tokens, or raw noisy logs/dumps that must NOT be stored?"),
    "category": Choice(
        question="Which Hindsight memory kind fits best?",
        options=["taste", "decision", "lesson", "motif", "reject"],
    ),
    "signal_quality": Score("How durable, specific, and reusable is this memory across future coding/creative threads?"),
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Local multimodal System-1 decision engine (Ollama gemma4:12b)",
                                 epilog="Exit 3 on abstention. Completed decisions, including rejection, exit 0.")
    ap.add_argument("--model", default="gemma4:12b")
    ap.add_argument("--state", default="", help="Text state (or '-' to read stdin)")
    ap.add_argument("--image", action="append", default=[], help="Image path (repeatable)")
    ap.add_argument("--audio", action="append", default=[], help="Audio path (repeatable)")
    ap.add_argument("--noul", action="append", default=[], help="Yes/No question (repeatable)")
    ap.add_argument("--score", action="append", default=[], help="1-5 rubric question (repeatable)")
    ap.add_argument("--preset", choices=["hindsight-gate"], help="Run a built-in question preset")
    args = ap.parse_args()

    state = sys.stdin.read() if args.state == "-" else args.state
    questions: dict[str, Primitive] = {}
    if args.preset == "hindsight-gate":
        questions.update(HINDSIGHT_GATE_QUESTIONS)
    for i, q in enumerate(args.noul, 1):
        questions[f"noul_{i}"] = Noul(q)
    for i, q in enumerate(args.score, 1):
        questions[f"score_{i}"] = Score(q)

    if not questions:
        ap.error("Provide --preset, --noul, or --score")

    eng = LocalDecisionEngine(model=args.model)
    res = eng.evaluate(questions, state=state, images=args.image, audios=args.audio)
    abstained = any(answer["abstained"] for answer in res["answers"].values())
    if args.preset == "hindsight-gate":
        a = res["answers"]
        res["admit_to_hindsight"] = bool(
            not abstained
            and a["is_verified_or_durable"]["value"]
            and not a["contains_secret_or_raw_dump"]["value"]
            and a["category"]["value"] != "reject"
            and a["signal_quality"]["raw_score"] >= 3.0
        )
    print(json.dumps(res, indent=2))
    if abstained:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
