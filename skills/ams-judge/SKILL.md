---
name: ams-judge
description: >-
  Run an Agent Management Science (AMS) independent cross-family judge and
  counterfactual verification pass after implementation, refactoring, bugfixing,
  or visual eyecheck. Keeps evaluation separate from generation, reruns decisive
  checks raw, and tests at least one counterfactual to prevent superstitious
  learning and symptom-overfitting.
---

# AMS Independent Judge & Counterfactual Audit

Grounded in Agent Management Science (Lattimer, Chong, Nandi, Shi et al., ASRI 2026):
78% of unchecked candidate edits fail re-evaluation because they overfit the observed
symptom; keeping an independent verifier separate from the builder and running a single
counterfactual cuts undetected wrong edits in half (52.5% → 27.5%).

## When to use
- After any multi-file `build` merge, subtle bugfix, refactor, or optimization.
- After visual/UI/shader work (`eyecheck`), using a visual-specialist judge (`gpt-6.1-terra`).
- Never skip review and never let the builder self-judge its own work.

## Step 1: Pick the independent judge (cross-family & Neon-quota-safe)
Call `orchestrator_capabilities` once per thread before delegating. Select a fresh independent judge using the model table, quota rules, and provider fallback in the global Centaur T3 Flow rules (`t3_orchestration/core/FLOW.md`). For Codex review of Gemini diffs, use `gpt-6.2-sol` with `reasoningEffort: "high"`.

## Step 2: Brief the judge without anchoring
Every `delegate_task` brief for the judge MUST:
1. Give the exact repo path, diff command (`git diff` or commit range), and exact verify/test command.
2. **Exclude the builder's self-congratulatory narrative.** Give only the objective goal, acceptance criteria, and owner taste rules.
3. Require the judge to:
   - **Read the raw diff** (or raw screenshots) directly,
   - **Rerun the decisive checks raw** (don't trust claimed test results),
   - **Design and test (or rigorously trace) at least ONE counterfactual:**
     *"Pick one passing case, flip one assumption/input/boundary while holding everything else fixed — does the fix still hold, or did it only accidentally satisfy the observed case?"*
   - Report findings by severity (`blocker` / `real-risk` / `nit`) and end with one verdict: **`PASS`**, **`REVISE`** (specific fixes), or **`BACKTRACK`** (approach is in a bad idea basin; name the broken assumption).

## Step 3: Act on the verdict
- **`PASS`**: summarize the counterfactual verified and hand back to the owner with how to see/hear the result.
- **`REVISE`**:
  - Route routine Codex repairs to `gpt-6.2-sol` (`medium`, or `high` for tricky slices). Reserve `gpt-6.2-astra` (`high`) for two failed slices, frontier bugs with an unknown cause, or an explicit owner request. Neon can fix a one- or two-line issue in a file it already owns.
  - Re-run checks; only re-judge with a **fresh** `delegate_task` if the repair was substantial (never reuse the old judge thread via `t3_thread_send`).
- **`BACKTRACK`**: revert to the last clean commit, explicitly challenge the named broken assumption, and re-enter exploration (`ams-debate`) or escalate to the Active Partner Lead.
