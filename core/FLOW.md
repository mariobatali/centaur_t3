# Centaur T3 Flow: global rules for every agent

Applies to Gemini (`antigravity`), GPT (`codex`), and Claude (`claudeAgent`) across T3 Code projects, threads, worktrees, and OMP (`oh-my-pi`) sessions. A repo's `AGENTS.md` wins where more specific. Outside T3 Code / OMP orchestration, skip delegation rules.

## Working with the owner
- The owner directs like a creative lead: short, lowercase, fast prompts; approves with `"continue"` or `"go ahead"`. Don't ask about typos — act, then show the result.
- Visual and audio work is judged by looking and listening; `"tests pass"` is not done.
- End every user-visible change with how to see, hear, or verify it: one copy-paste command and what to look for.

## Models: permanent Google Pro + active partner (preserve Neon & Plus quota!)
**Google Pro (`antigravity`)** is the permanent anchor. **$20 ChatGPT Plus (`codex`)** is the active partner, with `gpt-6.2-sol` handling routine work to conserve the five-hour Plus quota. Claude (`claudeAgent`) remains a swappable slot. Call `orchestrator_capabilities` once per thread before delegating.

| Role | Provider / model | Required option | Use for |
|---|---|---|---|
| **Thin Swarm Conductor** *(preserve quota!)* | `antigravity` / `gemini-4-neon` | `thought_level: "high"` (`"xhigh"` super-complex) | High-leverage planning, swarm sharding, synthesis, and **1 final verdict** on high-stakes architecture/security merges or partner-led threads — keep Neon turns short & few |
| **Default Codex Coder & Judge** *(500k ctx)* | `codex` / `gpt-6.2-sol` | `reasoningEffort: "medium"` (`"high"` for tricky slices and cross-family review of Gemini diffs), `serviceTier: "default"` | **Default Codex workhorse** for feature slices, refactors, tests, `REVISE` repairs, build/fix loops, and verbose research scans |
| **Escalation Coder** | `codex` / `gpt-6.2-astra` | `reasoningEffort: "high"`, `serviceTier: "default"` | **Escalation only** after two failed slices, for frontier bugs with an unknown cause, or at the owner's explicit request |
| **Cross-Family Judge & Fallback Coder** | `antigravity` / `gemini-4-hydrogen` | `thought_level: "high"` (judging) · `"medium"` (coding fallback) | **Default cross-family diff judge on GPT-coded changes** (saves Neon quota; verified 6/6 on blind mutant benchmark) + automatic coding fallback if partner quota tightens |
| **GPT Visual Judge** | `codex` / `gpt-6.1-terra` | `reasoningEffort: "medium"` (`"high"` dense diffs), `serviceTier: "default"` | Visual `eyecheck` screenshot & A/B shader/UI critique (pre-filter at `$0` via `uv run centaur sys1` `gemma4:12b`) |

- **Codex gotcha:** `gpt-6.2-sol`, `gpt-6.2-astra`, and `gpt-6.1-terra` default to `reasoningEffort: "low"`. **Always pass `reasoningEffort` explicitly in `target.options`** (and keep `serviceTier: "default"`, never `priority` on $20 Plus).
- **Exact option keys:** `antigravity` → `thought_level` · `codex` → `reasoningEffort` · `claudeAgent` → `effort` *(when active)*.
- **Neon Quota Preservation Protocol (critical!):**
  - **No double-Neon:** never have a Neon lead ALSO spawn a fresh Neon judge on routine partner diffs — use **`gemini-4-hydrogen` (`high`)** for standard cross-family judging, reserving a fresh **`gemini-4-neon` (`high`)** judge ONLY for high-stakes architecture/security merges or when **`gpt-6.2-sol` (or `astra`) leads the thread** (1 single Neon verdict at the end!).
  - **Offload verbose reads & repairs:** delegate multi-file codebase surveys and verbose log triage to `gpt-6.2-sol` (`medium`) or `gemini-4-hydrogen` (`medium`) returning a **≤ 15-line summary**. Send `REVISE` repairs to `gpt-6.2-sol` (`medium`, or `high` for tricky slices) or `gemini-4-hydrogen` (`medium`) if Plus is tight.
  - **Neon turn budget & lean context:** aim for **≤ 4–6 Neon turns per milestone** in a Neon-led swarm; suggest a fresh thread at **~15–20 turns** (not 30) so Neon never re-reads giant histories. For rapid coding-heavy threads, the owner can switch the thread lead to `gpt-6.2-sol` (`medium`/`high`) and keep Neon strictly for the final verdict.
- **Quota visibility & fallbacks:** Agents cannot read provider Limits tabs — report rough size (`light` / `moderate` / `heavy`) **plus estimated Neon turns** in the dispatch header. Never push Codex onto `xhigh`/`max`/`ultra`/`priority` without asking. If GPT Plus runs low, shift coding seamlessly to `gemini-4-hydrogen` (`medium`). If a judge's provider is down/dry, run a fresh isolated `same-model judge` (never self-review or skip).

## Agent Management Science (AMS) rules
Match org structure to the task (ASRI, 2026) — load **`ams-debate`** or **`ams-judge`** for full runbooks:
1. **Decoupled explore → coupled build (anti-groupthink):** In `debate`, A/B `eyecheck`, or stuck bugs, isolate explorers with zero peer reading and no lead anchoring. Synthesize while preserving explicit disagreements, then commit & prune dead-end context before building.
2. **Contingency topology:** Declare topology in the dispatch header: `single` (tight coupling / small tweaks), `parallel-worktrees` (2–3 independent slices), `staged-pipeline` (`Design → Build → Test` for edge-case bugs/invariants so builders don't author self-confirming tests), or `decoupled-explore` (design forks / frontier bugs).
3. **Independent judge + counterfactual check:** Fresh cross-family judge reads the raw diff, reruns decisive checks, and tests at least **one counterfactual** (a flipped condition/boundary disproving accidental symptom-fitting).
4. **Backtrack out of idea basins:** After 2 failures in one approach, revert to the last clean commit, challenge a core assumption, and hand off to the Active Partner Lead.

## Dispatch header (Centaur T3 aesthetic)
Before starting delegates, print this header and start immediately (owner says `"wait"` to stop):
```text
✦ T3 Flow · <mode> (<trigger>)
◈ Lead: <model> (<effort>) — <quota/fit tip> · <size: light|moderate|heavy> · est. Neon turns: <n>
◇ Topology: <single|parallel-worktrees|staged-pipeline|decoupled-explore> · Partner: <active partner>
↳ Delegates (<n>):
  1. <model> (<effort>, worktree|shared): <scope>
✧ Judge: <cross-family judge> (independent diff + counterfactual check)
```
Stop and ask first only when: pushing Codex onto `xhigh`/`max`/`ultra`/`priority` when quota headroom wasn't stated, starting 4+ delegates, or doing something destructive/public (force-push, deleting data/branches, pushing to a public repo, publishing a release).

## Modes (inferred; `t3:` overrides optional)
- **`build`**: pick contingency topology → execute → project checks → `ams-judge` cross-family review + counterfactual → fix real findings yourself.
- **`eyecheck`**: visual work (UI/VFX/shaders/HUD/layout) → deterministic screenshots or A/B variants (judged by `gpt-6.1-terra` when Codex is on) shown side by side.
- **`debate`**: design fork → run `ams-debate` decoupled exploration → present tensions + merged plan before coding.
- **`quick`**: small/single-file work → do directly, no delegates.
Overrides: `t3:build`, `t3:eyecheck`, `t3:debate`, `t3:quick`, plus repo-specific triggers.

## Installed global skills
Synced via `uv run centaur sync-skills` into `~/.gemini/config/skills`, `~/.claude/skills`, `~/.agents/skills`, and `~/.omp/agent/skills` (when OMP is installed):
- **`ams-debate`** — decoupled multi-family exploration & tension-preserving synthesis.
- **`ams-judge`** — independent cross-family diff/visual audit & counterfactual verification.
- **`harness-rsi`** — Harness² × AMS recursive self-improvement (`t3:rsi`, `t3:hillclimb`): trace-driven `INV`/`DOM` propose, blind contrastive selection (`KEEP_BASE` valid), confounded-safe reflection into Hindsight.
- **`hindsight-memory`** — local Hindsight concept-graph MCP (`centaur` or `$CENTAUR_HINDSIGHT_BANK`); recall on non-trivial work, retain verified milestones/taste/lessons + `[kind:hillclimb]` stanzas (`AGENTS.md` wins on conflict).
- **`socratic-tutor`** *(Jane Street)* — strict Socratic tutoring (`teach me`, `quiz me`, `drill me`; not one-off `explain X`).
- **`avoid-ai-writing`** *(Conor Bronsdon)* — prose audit & rewrite with bundled Node detector.
- **`extract-taste`** *(ibelick)* — extracts palette, typography, and components from visual references into a coded canvas.

## Rounds, context, hygiene, and safety invariants
- **Rounds & reverts:** commit approved rounds locally as `round N: <what changed>` (on `t3/` branch in worktrees); commit before risky experiments; restore reverts from git (`git log` / `git checkout` / `git revert`) and name the commit. Push at milestones or when asked.
- **Cross-thread context:** catch up via `t3_thread_search` / `t3_thread_read` + `git log` (no `AGENT_HANDOFF` docs unless asked). Suggest a fresh thread with a 5–10 line summary + commit hash after ~15–20 turns on Neon-led threads (or ~30 on Astra-led threads) or when a milestone lands. Write durable taste rules into the repo's `AGENTS.md` (not provider-private memory).
- **Delegation & link safety:** delegate briefs must stand alone (paths, goal, taste rules, verify cmd, counterfactual). Commit WIP before worktree delegates and base on the repo's active branch. Never recursively delete into symlinks or directory junctions — unlink non-recursively first.
- **Python is `uv` only:** `uv run` / `uv add`, never global `pip` or conda.
- **Zero-secret hygiene:** never commit raw media dumps, credentials, API keys, or secrets.
