# t3_orchestration (`centaur_t3`): control plane

This repo is the single source of truth for the **Centaur T3** setup across **Windows T3 Code** (`example-windows` or a private profile) and **Linux OMP (`oh-my-pi`)** (`linux-server`).

## What lives here
- `centaur_t3/`: pure-stdlib Python `>=3.12` package (`centaur` CLI via `uv run centaur ...`):
  - `paths.py`: OS-agnostic repo/workspace/toolchains resolution (`CENTAUR_TOOLCHAINS_ROOT` / `../_toolchains`), external/local profile lookup (`CENTAUR_PROFILES_DIR` -> `profiles.local/` -> `profiles/`), `CENTAUR_HINDSIGHT_BANK` default, and profile auto-detection.
  - `rules.py`: composes `core/FLOW.md` + optional `<profile>/overlay.md` and installs `CENTAUR_T3` blocks into `~/.claude/CLAUDE.md`, `~/.gemini/GEMINI.md`, `~/.codex/AGENTS.md`, and `~/.omp/agent/AGENTS.md` (when OMP is installed).
  - `skills.py`: installs 4 local + 3 upstream git skills from `core/skills.json` using POSIX symlinks or Windows directory junctions (with linked-worktree guard and non-recursive unlink) into `~/.gemini/config/skills`, `~/.claude/skills`, `~/.agents/skills`, and `~/.omp/agent/skills` (when OMP is installed).
  - `mcp.py`: wires Hindsight Streamable HTTP MCP into Antigravity, Claude, Codex, and OMP (`~/.omp/agent/mcp.json` when installed).
  - `hindsight.py`: cross-platform Hindsight controller (`start`, `stop`, `status`, `ui`) with `msvcrt`/`fcntl` locking, process ownership checks, a config fingerprint (`hindsight.config.json`), and an auto-observations threshold.
  - `sys1.py`: local multimodal System-1 (`Noul`/`Choice`/`Score`) gate backed by Ollama `gemma4:12b`.
  - `bootstrap.py`: 1-command installer & unified `--check` auditor.
- `core/FLOW.md`: 100% portable global rules (≤ 10 KB; zero machine-specific paths).
- `core/skills.json`: manifest for all 7 global skills.
- `profiles/example-windows/`: generic Windows T3 Code profile template (keep personal profiles in gitignored `profiles.local/` or `$CENTAUR_PROFILES_DIR`).
- `profiles/linux-server/`: headless Linux + OMP (`oh-my-pi`) overlay.
- `docs/`: `ARCHITECTURE.md`, `architecture.svg`, `PLAYBOOK.md`.

## Keeping a private T3 manifest true
If your private profile keeps a `t3_manifest.json`, never hand-edit it to describe a change you hope happened. After any T3 project, script, or theme change, regenerate it:
1. Call `t3_environment_read`, `t3_project_list`, and `t3_theme_read`.
2. Rewrite `t3_manifest.json` in the existing shape. Drop ids and timestamps, keep `archived` projects with `"archived": true`, and include machine paths as-is.
3. Diff it, then commit and push to your private profile repo.

When you change a T3 setting through the MCP tools, read it back (`t3_project_read` / `t3_project_list` / `t3_theme_read`) before reporting it done.

## Verification
```bash
uv run python -m unittest discover -s tests -v
uv run centaur check
```
