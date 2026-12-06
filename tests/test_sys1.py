import io
import json
import math
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from centaur_t3 import sys1


def run_cli(args, reply):
    output = io.StringIO()
    code = 0
    with patch("sys.argv", ["sys1.py", *args]), redirect_stdout(output):
        with patch.object(sys1.LocalDecisionEngine, "_single_token_logprobs", side_effect=reply):
            try:
                sys1.main()
            except SystemExit as exit_status:
                code = exit_status.code
    return code, json.loads(output.getvalue())


class DecisionTests(unittest.TestCase):
    def test_binary_abstains_when_supported_labels_have_less_than_half_the_mass(self):
        for logprob, expected_code in [(-10.0, 3), (math.log(0.5), 0)]:
            with self.subTest(logprob=logprob):
                evidence = [
                    {"token": "Y", "logprob": logprob},
                    {"token": "maybe", "logprob": math.log1p(-math.exp(logprob))},
                ]
                code, result = run_cli(["--noul", "Admit?"], lambda *a, **kw: ("Y", evidence, 1))
                answer = result["answers"]["noul_1"]
                self.assertEqual(code, expected_code)
                self.assertEqual(answer["value"], None if expected_code else True)
                self.assertEqual(answer["probability_true"], None if expected_code else 1.0)
                self.assertEqual(answer["confidence"], 0.0 if expected_code else 1.0)

    def test_binary_abstention(self):
        evidence = [{"token": "Y", "logprob": 0.0}]
        for text, tokens in [("Y", []), ("maybe", evidence), ("Y or N", evidence)]:
            with self.subTest(text=text):
                code, result = run_cli(["--noul", "Admit?"], lambda *a, **kw: (text, tokens, 1))
                answer = result["answers"]["noul_1"]
                self.assertEqual(code, 3)
                self.assertIsNone(answer["value"])
                self.assertIsNone(answer["probability_true"])
                self.assertEqual(answer["confidence"], 0.0)

    def test_preset_requires_evidence_for_every_answer(self):
        for missing in [None, *sys1.HINDSIGHT_GATE_QUESTIONS]:
            with self.subTest(missing=missing):
                def reply(system, prompt, **kwargs):
                    for key, q in sys1.HINDSIGHT_GATE_QUESTIONS.items():
                        if q.question in prompt:
                            token = {"is_verified_or_durable": "Y", "contains_secret_or_raw_dump": "N",
                                     "category": "A", "signal_quality": "4"}[key]
                            evidence = [] if key == missing else [{"token": token, "logprob": 0.0}]
                            return token, evidence, 1
                    self.fail(prompt)

                code, result = run_cli(["--preset", "hindsight-gate"], reply)
                self.assertEqual(code, 0 if missing is None else 3)
                self.assertEqual(result["admit_to_hindsight"], missing is None)
