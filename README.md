# `centaur-t3`: Cross-Platform T3 Code & OMP Control Plane

`centaur_t3` is a pure-Python (`uv`, stdlib-only) control plane for **Windows T3 Code** and **Linux compute servers with OMP (`oh-my-pi`)**. It unifies global agent rules, seven cross-provider skills, Hindsight concept-graph memory, and local System-1 (`gemma4:12b`) gating across Antigravity (Gemini), Codex (GPT), Claude, and OMP.

![Centaur T3 Constellation Architecture](docs/architecture.svg)

*See [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) for the full stack breakdown and day-to-day commands.*

## Repository Layout
- `centaur_t3/`: Python package & `centaur` CLI (`uv run centaur ...`)
- `core/FLOW.md` & `core/skills.json`: 100% portable rules & 7-skill manifest
- `skills/`: 4 local AMS/Hindsight skills (`ams-debate`, `ams-judge`, `harness-rsi`, `hindsight-memory`)
- `profiles/example-windows/`: Generic Windows T3 Code profile template
- `profiles/linux-server/`: Headless Linux + OMP (`oh-my-pi`) overlay
- `docs/`: [`ARCHITECTURE.md`](./docs/ARCHITECTURE.md), [`architecture.svg`](./docs/architecture.svg), and [`PLAYBOOK.md`](./docs/PLAYBOOK.md)
- `tests/`: unit tests (`uv run python -m unittest discover -s tests -v`)

## Quickstart: Windows (T3 Code)
1. Install **Git**, **uv**, **Ollama** (optional if `--skip-hindsight`), and **T3 Code**.
2. Clone `https://github.com/mariobatali/centaur_t3.git` into your workspace and run:
   ```powershell
   uv sync
   uv run centaur bootstrap --profile example-windows
   ```
3. Audit anytime:
   ```powershell
   uv run centaur check
   ```

## Private Machine Profiles & Custom Memory Bank
Keep machine-specific paths, project manifests, and themes out of this repo:
- **Local gitignored override:** copy `profiles/example-windows` to `profiles.local/<your-machine>/` and set `CENTAUR_PROFILE=<your-machine>`.
- **External private repo:** point `CENTAUR_PROFILES_DIR` at a directory in your own private config repo (lookup order: `$CENTAUR_PROFILES_DIR/<profile>` → `profiles.local/<profile>` → `profiles/<profile>`).
- **Custom Hindsight bank:** set `CENTAUR_HINDSIGHT_BANK=<your-bank>` (defaults to `centaur`).

## Quickstart: Linux Compute Server + OMP (`oh-my-pi`)
1. Install **Git**, **uv**, and optionally **Ollama** / **Node.js** / **omp**.
2. Clone `https://github.com/mariobatali/centaur_t3.git` and run:
   ```bash
   uv sync
   uv run centaur bootstrap --profile linux-server
   ```
   - Headless-safe: automatically skips T3 Desktop theme assets when `~/.t3/userdata` is absent.
   - Syncs user rules to `~/.omp/agent/AGENTS.md`, links skills in `~/.omp/agent/skills`, and wires Streamable HTTP MCP into `~/.omp/agent/mcp.json` whenever `~/.omp` or `omp` is present.
   - Auto-enables GPU reranking when CUDA or ROCm is detected.

## Common Commands
```bash
uv run centaur check                  # unified read-only audit (rules, skills, theme, MCP, live services)
uv run centaur sync-rules             # install core/FLOW.md + profile overlay for Claude, Gemini, Codex, and OMP
uv run centaur sync-skills [--update] # link 7 skills (symlinks on POSIX, junctions on Windows)
uv run centaur sync-mcp               # wire Hindsight MCP into Antigravity, Claude, Codex, and OMP
uv run centaur hindsight start|stop|status|ui
uv run centaur sys1 --preset hindsight-gate --state "..."
```
