# Centaur T3 Orchestration — Architecture

**Gemini (Antigravity), OpenAI (Codex), Claude, and OMP (`oh-my-pi`)** share one portable rulebook, seven skills, and one local concept-graph memory across both **Windows T3 Code** and **Linux compute servers**.

![T3 Orchestration Constellation Architecture](architecture.svg)

## Stack at a Glance

| Node | Models / Runtime | Purpose | Source |
|---|---|---|---|
| **Shared Core** | `core/FLOW.md` (≤ 10 KB), 7 skills, MCP, `centaur bootstrap` | One synced rulebook + portability spine across `~/.gemini`, `~/.codex`, `~/.claude`, and `~/.omp`. | [`core/FLOW.md`](../core/FLOW.md), [`bootstrap.py`](../centaur_t3/bootstrap.py) |
| **1 · Conductor** | `gemini-4-neon (high)` or Partner Lead | Plans, picks AMS topology, runs `ams-debate`, holds final verdict. | [`skills/ams-debate/SKILL.md`](../skills/ams-debate/SKILL.md) |
| **2 · Builders** | `gpt-6.2-sol` (`medium`, `high` for tricky slices) · `gpt-6.2-astra` (`high`, escalation only) | Parallel coding, `REVISE` fixes, and large scans in isolated git worktrees. | [`core/FLOW.md`](../core/FLOW.md) |
| **3 · Independent Judge** | Fresh model family, with `gpt-6.2-sol` (`high`) for Codex review of Gemini diffs | Audits raw diffs, reruns checks, and flips a boundary before merge. | [`skills/ams-judge/SKILL.md`](../skills/ams-judge/SKILL.md) |
| **4 · Visual & Local Gate** | `centaur sys1` (`Ollama gemma4:12b`) → `terra-6.1` / Claude + `extract-taste` | Local multimodal pre-filter (abstains on weak logprobs) + A/B visual critique. | [`sys1.py`](../centaur_t3/sys1.py) |
| **5 · Shared Memory** | `Ollama :11434` (`gemma4:12b`, 16K, `think=off`) + `Hindsight :8888` (`pg0`, `hs-rerank-1`) | Serves recall and agentic reflect over MCP and HTTP. | [`hindsight.py`](../centaur_t3/hindsight.py), [`mcp.py`](../centaur_t3/mcp.py) |
| **6 · Recursive Hillclimb** | `harness-rsi` + Hindsight `[kind:hillclimb]` ledger | Freezes baselines, tests proposals blind, promotes only proven `KEEP` wins. | [`skills/harness-rsi/SKILL.md`](../skills/harness-rsi/SKILL.md) |

## Day-to-Day Commands (Windows & Linux)

```bash
# Audit rules, 7 skills, theme (when T3 Desktop exists), MCP, and live services
uv run centaur check

# Bring local memory back up after a reboot
uv run centaur hindsight start

# Open Hindsight's visual graph dashboard on http://localhost:9999 (auto-starts Hindsight if needed)
uv run centaur hindsight ui
```

On Windows AMD systems where Ollama's ROCm runner supports Flash Attention, enable it for the Windows user to accelerate reflect prompt processing.

```powershell
[Environment]::SetEnvironmentVariable('OLLAMA_FLASH_ATTENTION', '1', 'User')
```

Quit the running Ollama server or tray app before starting it again. Centaur reads the user setting when it launches Ollama, including from a shell opened before the setting changed. A nonempty value in the launching process takes precedence.

On Windows, Centaur allows 60 seconds per reflect model call by default so a cold Ollama load has time to finish. `HINDSIGHT_API_REFLECT_LLM_TIMEOUT` or `HINDSIGHT_API_LLM_TIMEOUT` can override that deadline. Run `uv run centaur hindsight status` to compare the requested timeout with the most recent launch.
