## Machine Profile: Linux Compute Server + OMP (`oh-my-pi`)

- **Headless / SSH operation:** no GUI browser or desktop theme is required; skip T3 Desktop theme assets when `~/.t3/userdata` is absent.
- **OMP (`oh-my-pi`) inheritance:** user rules (`~/.omp/agent/AGENTS.md`), skills (`~/.omp/agent/skills` via POSIX symlinks), and Hindsight MCP (`~/.omp/agent/mcp.json`) are synced automatically by `uv run centaur bootstrap --profile linux-server`.
- **OMP LSP / DAP & role routing:** prefer OMP's native LSP/DAP diagnostics and fast read-only subagents for codebase surveys, keeping `centaur` AMS debate/judge protocols for high-stakes cross-family reviews and counterfactual checks.
- **Local Hindsight & GPU:** Hindsight runs headless on `127.0.0.1:8888` using `.venv/bin/hindsight-api` and `fcntl` locking. When CUDA or ROCm is detected (`nvidia-smi` / `rocminfo` / `/dev/kfd`), `centaur hindsight start` leaves `HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU` unset/false so the reranker can use GPU acceleration; otherwise it defaults to CPU.
- **Workspace root:** `{{WORKSPACE_ROOT}}` · **Toolchains root:** `{{TOOLCHAINS_ROOT}}`.
