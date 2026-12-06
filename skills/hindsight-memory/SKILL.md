---
name: hindsight-memory
description: >-
  Use the local Hindsight concept-graph memory server (default bank `centaur` or `$CENTAUR_HINDSIGHT_BANK`)
  to recall cross-session taste rules, architecture decisions, and project motifs,
  or to retain verified milestones and post-judge lessons without introducing
  superstitious learning across Antigravity, Codex, and Claude.
---

# Curated Hindsight Concept-Graph Memory (AMS-Safe)

Hindsight runs locally (`http://127.0.0.1:8888/mcp/<bank>/`, backed by
embedded `pg0` Postgres + local Ollama `gemma4:12b`, zero API cost) and is wired
into **Antigravity**, **Codex**, and **Claude** as one shared concept graph.

## When to recall / reflect
- Starting a non-trivial feature, visual/audio pass, or cross-project task: call
  `recall` with the project name + topic (e.g. `"my-game waveform HUD taste"`
  or `"my-app render motifs"`).
- Looking for higher-level patterns or cross-project connections ("what did we
  decide about X across threads?"): call `reflect`.
- If the Hindsight MCP server isn't running, tell the owner they can start it
  with `uv run centaur hindsight start` (or the `Start Hindsight Memory` saved script) and
  continue normally using `AGENTS.md` + `git log`.

## AMS anti-superstitious-learning retain rules
Unfiltered auto-ingestion poisons future threads with rejected guesses and
accidental flukes. **Be strictly selective when calling `retain`:**

**DO retain (verified signal only):**
1. **Approved rounds & landed milestones:** what shipped, why that approach won,
   and the commit hash.
2. **Durable owner taste & creative motifs:** visual, audio, pacing, and aesthetic
   preferences (also write repo-specific hard rules into that repo's `AGENTS.md`).
3. **Post-judge lessons & failed idea basins:** root causes verified by a
   counterfactual check, or dead-end approaches to avoid repeating.

**NEVER retain:**
- Mid-turn guesses, unverified hypotheses, or raw terminal/build logs.
- Rejected experiments (unless explicitly tagged as a failed basin to avoid).
- Secrets, tokens, credentials, or raw personal Takeout dumps.

## Tagging format
Prefix every `retain` payload with clean structured headers so the entity/concept
graph links projects and themes cleanly:

```text
[project:my-game] [kind:taste|decision|lesson|motif] [ref:<commit-or-round>]
<concise, concrete factual statement of what held true and why>
```

## Formal Hillclimbing Stanza (AMS Ratchet Protocol)
During any iterative optimization / hillclimb, Hindsight serves as the **cross-session
experiment ledger & MAP-Elites basin archive** to prevent AMS Winner's Curse and
repeated dead ends.

1. **Pre-round recall (check champion & dead basins first):**
   Before proposing mutations, call `recall` with `[project:<name>] [kind:hillclimb]`
   and the target subsystem. Load the current champion commit/metrics and every
   previously rejected basin so explorers never repeat failed ideas.
2. **Promotion criteria (what makes a hillclimb real):**
   Promote a candidate over the champion **only** when all three hold:
   - **Baseline measured first** on the parent commit using the exact same eval.
   - **Held-out counterfactual passed** (a blind/unseen fixture, seed, or flipped
     boundary the mutator never saw — prevents symptom-overfitting).
   - **Net improvement without guardrail regression** (e.g., equal/higher quality at
     lower Neon turn cost, or higher continuous `centaur sys1` expected score + cross-family
     judge `PASS`).
3. **Structured ledger retain (winners AND failed basins — never mid-guess):**
   After evaluating each round, retain one structured stanza:
   ```text
   [project:<name>] [kind:hillclimb] [round:<N>] [verdict:KEEP|REVERT|BACKTRACK] [ref:<commit>]
   Target: <subsystem / objective>
   Baseline: <parent commit + exact measured metric(s)>
   Mutation: <1-line hypothesis tested>
   Eval: <primary metric result> | Counterfactual: <blind/held-out result>
   Cost: <Neon turns / Astra turns / local $0>
   Lesson: <why it won, OR the broken assumption / dead basin to avoid>
   ```
4. **Backtrack trigger:**
   After **2 consecutive `REVERT` rounds** in the same idea basin, retain a
   `[verdict:BACKTRACK]` stanza naming the broken assumption, revert to the last
   champion commit, and run `ams-debate` to jump into a new basin.

## Authority rule
If a recalled memory conflicts with the live codebase or a repo's `AGENTS.md`,
**the live codebase and `AGENTS.md` ALWAYS win.** Follow the repo, then call
`retain` with a concise correction so the concept graph updates cleanly.
