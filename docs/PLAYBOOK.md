# Centaur T3 Flow Playbook

Practical patterns for running **Google Pro (Antigravity: Gemini 4 Neon + Hydrogen)** as the locked-in anchor paired with a swappable **Active Partner (GPT/Codex OR Claude)**, across **Windows T3 Code** and **Linux OMP (`oh-my-pi`)**, grounded in **Agent Management Science (AMS)**. The rules agents follow live in [`core/FLOW.md`](../core/FLOW.md); this page is for you.

## 1. Permanent Google Pro + ChatGPT Plus (preserve Neon & Plus quota)
Use `gpt-6.2-sol` with `reasoningEffort: "medium"` for routine Codex work and `"high"` for tricky slices and cross-family review of Gemini diffs. Reserve `gpt-6.2-astra` at `"high"` for two failed slices, frontier bugs with an unknown cause, or an explicit owner request. Say `"save GPT"` to shift coding to Hydrogen. [Centaur T3 Flow](../core/FLOW.md)

## 2. Agent Management Science (AMS) topologies
Instead of forcing every task through one rigid pattern, the lead declares a **Topology** in the `✦ T3 Flow` dispatch header based on coupling and risk:

| Topology | When to use | Why (AMS finding) |
|---|---|---|
| `single` | Small tweaks, tightly coupled shared state, straightforward fixes | Flat tight loops beat over-splitting when information exchange is high |
| `parallel-worktrees` | 2–3 cleanly separable slices | Decoupled teams avoid interference on independent subtasks |
| `staged-pipeline` (`Design → Build → Test`) | Edge-case bugs, subtle regressions, high-stakes invariants | Separating test/spec from implementation prevents self-confirming checks |
| `decoupled-explore` | Design forks, A/B `eyecheck`, hard frontier bugs | Private independent passes prevent groupthink; synthesize while preserving disagreements, then commit & prune context |

Every non-trivial change finishes with an **independent cross-family judge** that reads the raw diff, reruns decisive checks, and tests at least **one counterfactual** so fixes don't merely overfit the single observed symptom.

## 3. Global skills (all providers + OMP)
Managed via [`core/skills.json`](../core/skills.json) and linked with `uv run centaur sync-skills`:
- **`ams-debate`** *(local)* — decoupled multi-family exploration, tension-preserving synthesis, and pruned spec handoff.
- **`ams-judge`** *(local)* — independent cross-family diff/visual verification + mandatory counterfactual test (`PASS / REVISE / BACKTRACK`).
- **`harness-rsi`** *(local)* — Harness² × AMS × Hindsight recursive self-improvement (`t3:rsi` / `t3:hillclimb`).
- **`hindsight-memory`** *(local)* — AMS-safe curated concept-graph & formal hillclimb ledger rules for local Hindsight (`http://127.0.0.1:8888/mcp/<bank>/`, default `centaur`, `$0` API cost). Start/stop anytime via `uv run centaur hindsight start|stop|status`; run `$0` local multimodal `Noul`/`Choice`/`Score` checks via `uv run centaur sys1`.
- **`socratic-tutor`** *(Jane Street)* — say `"teach me <topic>"`, `"quiz me on <topic>"`, or `"drill me on <topic>"`.
- **`avoid-ai-writing`** *(Conor Bronsdon)* — say `"clean up AI writing"`, `"audit for AI tells"`, or `"remove AI-isms"`.
- **`extract-taste`** *(ibelick)* — extracts palette, typography, and components from visual references into a coded canvas.

## 4. Visual aesthetic (Custom T3 theme)
T3 Code supports custom themes (placed in `<profile>/theme/`) paired with compact celestial `✦ / ◈ / ◇ / ↳ / ✧` dispatch headers.

## 5. How to talk to it
- **Just describe what you want.** The lead picks the mode + AMS topology and prints the `✦ T3 Flow` header before starting. Say **"wait"** to stop it.
- **Optional overrides:** `t3:quick`, `t3:debate`, `t3:build`, `t3:eyecheck`, and repo-specific triggers.
