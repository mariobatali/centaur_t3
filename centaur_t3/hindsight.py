"""Cross-platform Hindsight concept-graph memory controller."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterator

from centaur_t3.paths import get_home, get_repo_root, get_toolchains_root, omp_installed


_REFLECT_TIMEOUT_ENV = "HINDSIGHT_API_REFLECT_LLM_TIMEOUT"
_PROC_ROOT = Path("/proc")


def get_hindsight_root(toolchains_root: Path | None = None, repo_root: Path | None = None) -> Path:
    t_root = toolchains_root or get_toolchains_root(repo_root)
    return (t_root / "hindsight").resolve()


def get_hindsight_exe(hindsight_root: Path) -> Path:
    if os.name == "nt":
        return hindsight_root / ".venv" / "Scripts" / "hindsight-api.exe"
    return hindsight_root / ".venv" / "bin" / "hindsight-api"


def find_ollama_exe() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            candidate = Path(local_app) / "Programs" / "Ollama" / "ollama.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def test_http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 400
    except Exception:
        return False


def get_bank_node_count(
    port: int,
    bank: str,
    hindsight_root: Path,
    *,
    persist: bool = False,
) -> int:
    """Read live stats or the last count for this endpoint. Persist under the controller lock."""
    cache_file = hindsight_root / "hindsight.nodecount.json"
    key = f"{port}:{bank}"
    bank_path = urllib.parse.quote(bank, safe="")
    stats_url = f"http://127.0.0.1:{port}/v1/default/banks/{bank_path}/stats"
    count = None
    try:
        with urllib.request.urlopen(stats_url, timeout=2.0) as resp:
            stats = json.loads(resp.read().decode("utf-8"))
        if isinstance(stats, dict) and stats.get("total_nodes") is not None:
            count = int(stats["total_nodes"])
    except (OSError, ValueError, TypeError, OverflowError):
        pass

    if count is not None and not persist:
        return count

    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if not isinstance(cache, dict):
        # A legacy scalar does not identify the port or bank it came from.
        cache = {}

    if count is None:
        cached_count = cache.get(key)
        return cached_count if type(cached_count) is int and cached_count >= 0 else 0

    if hindsight_root.is_dir():
        cache[key] = count
        pending = cache_file.with_suffix(".tmp")
        try:
            pending.write_text(json.dumps(cache) + "\n", encoding="utf-8")
            pending.replace(cache_file)
            (hindsight_root / "hindsight.nodecount.txt").unlink(missing_ok=True)
        except OSError:
            pass
    return count


def build_launch_config(
    model: str,
    port: int,
    bank: str,
    enable_observations: bool,
) -> dict[str, object]:
    config: dict[str, object] = {
        "model": model,
        "port": port,
        "bank": bank,
        "reranker_model": "hindsight-ai/hs-rerank-1",
        "bucket_batching": "true",
        "ollama_num_ctx": "16384",
        "enable_observations": "true" if enable_observations else "false",
    }
    reflect_timeout = os.environ.get(_REFLECT_TIMEOUT_ENV) or os.environ.get("HINDSIGHT_API_LLM_TIMEOUT")
    if not reflect_timeout and os.name == "nt":
        # A cold local Ollama model load can consume Hindsight's 30-second reflect deadline.
        reflect_timeout = "60"
    if reflect_timeout:
        config["reflect_llm_timeout"] = reflect_timeout
    return config


def serialize_config(config: dict[str, object]) -> str:
    return json.dumps(config, separators=(",", ":"))


def check_config_fingerprint(config_file: Path, requested: dict[str, object]) -> tuple[bool, str | None]:
    """Return (matches, recorded_raw_text)."""
    if not config_file.is_file():
        return False, None
    recorded = config_file.read_text(encoding="utf-8").strip()
    return recorded == serialize_config(requested), recorded


def detect_gpu_accelerator() -> bool:
    """Return True if CUDA or ROCm tooling/device is detected."""
    if shutil.which("nvidia-smi") or shutil.which("rocminfo"):
        return True
    if os.name != "nt" and Path("/dev/kfd").exists():
        return True
    return False


@contextlib.contextmanager
def _controller_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def _get_process_executable(pid: int) -> str | None:
    if pid <= 0:
        return None
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value
            return None
        finally:
            kernel32.CloseHandle(handle)
    else:
        if _PROC_ROOT.is_dir():
            try:
                return os.readlink(_PROC_ROOT / str(pid) / "exe")
            except OSError:
                return None
        res = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
        return None


def _is_owned_hindsight_process(
    exe_path: str | None,
    hindsight_root: Path,
    required_exe: Path | None = None,
) -> bool:
    if not exe_path:
        return False
    norm_exe = os.path.normcase(os.path.abspath(exe_path))
    norm_root = os.path.normcase(os.path.abspath(str(hindsight_root))).rstrip("\\/") + os.sep
    if not norm_exe.startswith(norm_root):
        return False
    if required_exe is not None:
        norm_req = os.path.normcase(os.path.abspath(str(required_exe)))
        if norm_exe != norm_req:
            return False
    return True


def _hindsight_process_path(pid: int, hindsight_root: Path, required_exe: Path | None = None) -> str | None:
    exe = _get_process_executable(pid)
    if os.name == "nt":
        return exe if _is_owned_hindsight_process(exe, hindsight_root, required_exe) else None
    if not exe or not os.path.isabs(exe):
        return None

    expected = os.path.realpath(required_exe or get_hindsight_exe(hindsight_root))
    if not _is_owned_hindsight_process(expected, hindsight_root.resolve()):
        return None
    if os.path.realpath(exe) == expected:
        return exe

    # A POSIX console script is run by its shebang interpreter. Only accept
    # Python's script position, excluding -c, -m, and arguments to other tools.
    if not re.fullmatch(r"python(?:\d+(?:\.\d+)*t?)?", os.path.basename(exe)):
        return None
    try:
        argv = (_PROC_ROOT / str(pid) / "cmdline").read_bytes().split(b"\0", 3)
    except OSError:
        return None
    scripts = argv[:1]
    if len(argv) > 1:
        script_arg = 1
        if argv[1] in {b"--", b"-B", b"-E", b"-I", b"-O", b"-OO", b"-P", b"-s", b"-S", b"-u"}:
            script_arg = 2
        scripts += argv[script_arg:script_arg + 1]
    for script in scripts:
        script_path = os.fsdecode(script)
        if os.path.isabs(script_path) and os.path.realpath(script_path) == expected:
            return script_path
    return None


def _terminate_pid_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, text=True)
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.2)
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        # SIGKILL is asynchronous. /proc drops exe on exit, even for zombies.
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline and _get_process_executable(pid) is not None:
            time.sleep(0.05)


def stop_verified_pid(pid: int, hindsight_root: Path, required_exe: Path | None = None) -> bool:
    """Terminate a verified process and confirm it no longer owns the PID."""
    process_path = _hindsight_process_path(pid, hindsight_root, required_exe)
    if process_path is None:
        return False
    try:
        _terminate_pid_tree(pid)
    except OSError as exc:
        print(f"Could not stop PID {pid}: {exc}")
    if _hindsight_process_path(pid, hindsight_root, required_exe) is not None:
        return False
    print(f"Stopped PID {pid} ({process_path}).")
    return True


def _find_owned_pids(hindsight_root: Path) -> list[int]:
    pids: list[int] = []
    if os.name == "nt":
        escaped = str(hindsight_root).replace("'", "''")
        ps_cmd = (
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
            f"$_.ExecutablePath.StartsWith('{escaped}\\', [StringComparison]::OrdinalIgnoreCase) "
            "} | Select-Object -ExpandProperty ProcessId"
        )
        res = subprocess.run(["pwsh", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                line = line.strip()
                if line.isdigit():
                    pids.append(int(line))
    else:
        if _PROC_ROOT.is_dir():
            for entry in _PROC_ROOT.iterdir():
                if entry.name.isdigit():
                    pid = int(entry.name)
                    if _hindsight_process_path(pid, hindsight_root) is not None:
                        pids.append(pid)
    return pids


def _apply_windows_ollama_user_env(env: dict[str, str]) -> None:
    """Honor the user's Flash Attention setting even from an older shell."""
    import winreg

    name = "OLLAMA_FLASH_ATTENTION"
    if env.get(name):
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
    except OSError:
        return
    if kind == winreg.REG_SZ:
        env[name] = value
    elif kind == winreg.REG_EXPAND_SZ:
        env[name] = winreg.ExpandEnvironmentStrings(value)


def ensure_ollama_running(ollama_num_ctx: str = "16384") -> None:
    if test_http_ok("http://127.0.0.1:11434/api/tags"):
        return
    ollama_exe = find_ollama_exe()
    if not ollama_exe:
        raise RuntimeError("Ollama not found on PATH. Install Ollama first (https://ollama.com).")
    print("Starting headless Ollama server...")
    env = os.environ.copy()
    env["OLLAMA_CONTEXT_LENGTH"] = ollama_num_ctx
    popen_kwargs: dict = {
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        _apply_windows_ollama_user_env(env)
        popen_kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True
    subprocess.Popen([ollama_exe, "serve"], **popen_kwargs)
    for _ in range(15):
        time.sleep(1.0)
        if test_http_ok("http://127.0.0.1:11434/api/tags"):
            return
    raise RuntimeError("Ollama failed to listen on 127.0.0.1:11434")


def run_hindsight(
    action: str,
    model: str = "gemma4:12b",
    bank: str | None = None,
    port: int = 8888,
    ui_port: int = 9999,
    observations_threshold: int = 200,
    toolchains_root: Path | None = None,
    repo_root: Path | None = None,
    home: Path | None = None,
) -> int:
    """Execute Hindsight controller action: start, stop, status, or ui."""
    from centaur_t3.paths import get_default_bank

    bank_name = bank or get_default_bank()
    r_root = repo_root or get_repo_root()
    h_root = get_hindsight_root(toolchains_root=toolchains_root, repo_root=r_root)
    h_exe = get_hindsight_exe(h_root)
    home_dir = home or get_home()

    health_url = f"http://127.0.0.1:{port}/health"
    mcp_url = f"http://127.0.0.1:{port}/mcp/{bank_name}/"
    pid_file = h_root / "hindsight.pid"
    config_file = h_root / "hindsight.config.json"

    def show_launch_config(req_config: dict[str, object]) -> None:
        matches, recorded = check_config_fingerprint(config_file, req_config)
        print(f"Requested config: {serialize_config(req_config)}")
        if recorded:
            print(f"Last launch:      {recorded}")
        if not matches:
            print("WARNING: Launch config is missing or differs from the requested config. Restart Hindsight to apply it.")

    if action == "ui":
        rc = run_hindsight(
            "start",
            model=model,
            bank=bank,
            port=port,
            ui_port=ui_port,
            observations_threshold=observations_threshold,
            toolchains_root=toolchains_root,
            repo_root=r_root,
            home=home_dir,
        )
        if rc != 0:
            return rc

        ui_dir = h_root / "ui"
        ui_cli = ui_dir / "node_modules" / "@vectorize-io" / "hindsight-control-plane" / "bin" / "cli.js"
        if not ui_cli.is_file():
            npm_cmd = shutil.which("npm")
            if not npm_cmd:
                raise RuntimeError("npm not found on PATH; install Node.js to run the Hindsight Dashboard.")
            print(f"Installing Hindsight Control Plane UI into {ui_dir}...")
            ui_dir.mkdir(parents=True, exist_ok=True)
            res = subprocess.run(
                [npm_cmd, "install", "--prefix", str(ui_dir), "--no-audit", "--no-fund", "@vectorize-io/hindsight-control-plane"],
                check=False,
            )
            if res.returncode != 0:
                raise RuntimeError(f"Failed to install @vectorize-io/hindsight-control-plane (exit {res.returncode})")

        ui_url = f"http://localhost:{ui_port}"
        ui_health = f"http://127.0.0.1:{ui_port}/dashboard"
        if test_http_ok(ui_health, timeout=2.0):
            print(f"Hindsight Dashboard is already UP at {ui_url}")
            return 0

        node_cmd = shutil.which("node")
        if not node_cmd:
            raise RuntimeError("node not found on PATH; install Node.js to run the Hindsight Dashboard.")
        api_url = f"http://127.0.0.1:{port}"
        print(f"Starting Hindsight Dashboard at {ui_url} (API: {api_url})...")
        res = subprocess.run([node_cmd, str(ui_cli), "--port", str(ui_port), "--hostname", "127.0.0.1", "--api-url", api_url])
        return res.returncode

    if action == "status":
        node_count = get_bank_node_count(port, bank_name, h_root, persist=False)
        enable_obs = node_count >= observations_threshold
        req_config = build_launch_config(model, port, bank_name, enable_obs)
        ollama_up = test_http_ok("http://127.0.0.1:11434/api/tags")
        hs_up = test_http_ok(health_url)
        ui_up = test_http_ok(f"http://127.0.0.1:{ui_port}/dashboard")
        obs_label = f"auto-ON ({node_count}/{observations_threshold} facts)" if enable_obs else f"auto-OFF ({node_count}/{observations_threshold} facts)"
        print(f"Install root:      {h_root}")
        print(f"Ollama (11434):    {'UP' if ollama_up else 'DOWN'}")
        print(f"Hindsight ({port}): {'UP' if hs_up else 'DOWN'}")
        print(f"Dashboard ({ui_port}): {f'UP (http://localhost:{ui_port})' if ui_up else 'stopped (run uv run centaur hindsight ui)'}")
        print(f"Observations:      {obs_label}")
        print(f"MCP endpoint:      {mcp_url}")
        show_launch_config(req_config)

        print("\nMCP client wiring:")
        gem_cfg = home_dir / ".gemini" / "config" / "mcp_config.json"
        cdx_cfg = home_dir / ".codex" / "config.toml"
        cld_cfg = home_dir / ".claude.json"
        omp_cfg = home_dir / ".omp" / "agent" / "mcp.json"

        gem_wired = gem_cfg.is_file() and "hindsight" in gem_cfg.read_text(encoding="utf-8")
        cdx_wired = cdx_cfg.is_file() and "[mcp_servers.hindsight]" in cdx_cfg.read_text(encoding="utf-8")
        cld_wired = cld_cfg.is_file() and "hindsight" in cld_cfg.read_text(encoding="utf-8")
        print(f"  Antigravity: {'wired' if gem_wired else 'not wired'} ({gem_cfg})")
        print(f"  Codex:       {'wired' if cdx_wired else 'not wired'} ({cdx_cfg})")
        print(f"  Claude:      {'wired' if cld_wired else 'not wired'} ({cld_cfg})")
        if omp_installed(home_dir):
            omp_wired = omp_cfg.is_file() and "hindsight" in omp_cfg.read_text(encoding="utf-8")
            print(f"  OMP:         {'wired' if omp_wired else 'not wired'} ({omp_cfg})")
        return 0

    if not h_root.is_dir():
        if action == "stop":
            return 0
        raise FileNotFoundError(f"Missing Hindsight installation at {h_root}. Run `uv run centaur bootstrap` first.")

    with _controller_lock(h_root / "controller.lock"):
        if action == "stop":
            get_bank_node_count(port, bank_name, h_root, persist=True)
            recorded_pid = None
            if pid_file.is_file():
                raw_pid = pid_file.read_text(encoding="utf-8").strip()
                if raw_pid.isdigit():
                    recorded_pid = int(raw_pid)
                    stop_verified_pid(recorded_pid, h_root, required_exe=h_exe)
            for owned_pid in _find_owned_pids(h_root):
                if owned_pid != recorded_pid:
                    stop_verified_pid(owned_pid, h_root)
            remaining = set(_find_owned_pids(h_root))
            if recorded_pid is not None and _hindsight_process_path(recorded_pid, h_root, h_exe) is not None:
                remaining.add(recorded_pid)
            if remaining:
                print(f"Hindsight still running (PIDs: {', '.join(map(str, sorted(remaining)))}).")
                return 1
            for f in (pid_file, config_file):
                if f.is_file():
                    f.unlink()
            return 0

        if action == "start":
            if not h_exe.is_file():
                raise FileNotFoundError(
                    f"hindsight-api not found at {h_exe}. Run `uv run centaur bootstrap` or `cd {h_root} && uv add hindsight-api`."
                )

            node_count = get_bank_node_count(port, bank_name, h_root, persist=True)
            req_config = build_launch_config(model, port, bank_name, node_count >= observations_threshold)
            ensure_ollama_running(str(req_config["ollama_num_ctx"]))
            print("Ollama is UP (127.0.0.1:11434).")

            if test_http_ok(health_url):
                show_launch_config(req_config)
                print(f"Hindsight is already UP at {health_url}")
                return 0

            logs_dir = h_root / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            stdout_log = logs_dir / "hindsight.out.log"
            stderr_log = logs_dir / "hindsight.err.log"

            env = os.environ.copy()
            env["HINDSIGHT_API_HOST"] = "127.0.0.1"
            env["HINDSIGHT_API_PORT"] = str(port)
            env["HINDSIGHT_API_LLM_PROVIDER"] = "ollama"
            env["HINDSIGHT_API_LLM_MODEL"] = model
            env["HINDSIGHT_API_LLM_MAX_CONCURRENT"] = "1"
            env["HINDSIGHT_API_LLM_OLLAMA_NUM_CTX"] = str(req_config["ollama_num_ctx"])
            if "reflect_llm_timeout" in req_config:
                env[_REFLECT_TIMEOUT_ENV] = str(req_config["reflect_llm_timeout"])
            env["HINDSIGHT_API_RERANKER_PROVIDER"] = "local"
            env["HINDSIGHT_API_RERANKER_LOCAL_MODEL"] = str(req_config["reranker_model"])
            env["HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU"] = "false" if detect_gpu_accelerator() else "true"
            env["HINDSIGHT_API_RERANKER_LOCAL_BUCKET_BATCHING"] = str(req_config["bucket_batching"])
            env["HINDSIGHT_API_ENABLE_OBSERVATIONS"] = str(req_config["enable_observations"])
            env["HINDSIGHT_API_MCP_ENABLED"] = "true"
            env["HINDSIGHT_API_SKIP_LLM_VERIFICATION"] = "true"

            if config_file.is_file():
                config_file.unlink()

            print(f"Starting Hindsight API + MCP server ({mcp_url})...")
            out_fh = open(stdout_log, "w", encoding="utf-8")
            err_fh = open(stderr_log, "w", encoding="utf-8")
            try:
                popen_kwargs: dict = {
                    "cwd": str(h_root),
                    "env": env,
                    "stdout": out_fh,
                    "stderr": err_fh,
                }
                if os.name == "nt":
                    popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
                else:
                    popen_kwargs["start_new_session"] = True
                proc = subprocess.Popen([str(h_exe)], **popen_kwargs)
            finally:
                out_fh.close()
                err_fh.close()

            pid_file.write_text(str(proc.pid), encoding="utf-8")
            for _ in range(45):
                time.sleep(2.0)
                if proc.poll() is not None:
                    raise RuntimeError(f"Hindsight exited during startup. Check {stderr_log}")
                if test_http_ok(health_url):
                    config_file.write_text(serialize_config(req_config), encoding="utf-8")
                    print(f"Hindsight is READY at {mcp_url}")
                    return 0
            raise RuntimeError(f"Hindsight did not become healthy within 90s. Check {stderr_log}")

    raise ValueError(f"Unknown action: {action}")
