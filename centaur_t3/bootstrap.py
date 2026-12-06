"""Cross-platform 1-command bootstrap and unified --check auditor."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path

from centaur_t3 import hindsight, mcp, rules, skills
from centaur_t3.paths import (
    detect_profile,
    get_default_bank,
    get_home,
    get_profile_dir,
    get_repo_root,
    get_toolchains_root,
)


def _step(title: str) -> None:
    print(f"\n==> {title}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ollama_tags(timeout: float = 5.0) -> list[str]:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [str(m.get("name", "")) for m in data.get("models", []) if isinstance(m, dict)]


def run_bootstrap(
    check: bool = False,
    profile: str | None = None,
    skip_hindsight: bool = False,
    skip_ollama_pull: bool = False,
    model: str = "gemma4:12b",
    bank: str | None = None,
    port: int = 8888,
    repo_root: Path | None = None,
    home: Path | None = None,
    toolchains_root: Path | None = None,
) -> int:
    """Install or audit the complete Centaur T3 environment."""
    r_root = (repo_root or get_repo_root()).resolve()
    home_dir = home or get_home()
    t_root = toolchains_root or get_toolchains_root(r_root)
    prof = detect_profile(profile, repo_root=r_root, home=home_dir)
    prof_dir = get_profile_dir(prof, repo_root=r_root)
    bank_name = bank or get_default_bank()

    h_root = hindsight.get_hindsight_root(toolchains_root=t_root, repo_root=r_root)
    h_exe = hindsight.get_hindsight_exe(h_root)
    mcp_url = f"http://127.0.0.1:{port}/mcp/{bank_name}/"
    health_url = f"http://127.0.0.1:{port}/health"
    issues: list[str] = []

    # 1. Prerequisites
    _step(f"Checking prerequisites (profile: {prof})")
    has_git = shutil.which("git") is not None
    has_uv = shutil.which("uv") is not None
    ollama_exe = hindsight.find_ollama_exe()
    has_ollama = ollama_exe is not None
    has_node = shutil.which("node") is not None
    print(
        f"  git: {'OK' if has_git else 'missing'} | "
        f"uv: {'OK' if has_uv else 'missing'} | "
        f"ollama: {'OK' if has_ollama else 'missing'} | "
        f"node: {'OK' if has_node else 'missing'}"
    )
    print(f"  toolchains root: {t_root}")
    if not has_git:
        if check:
            issues.append("git missing")
        else:
            raise RuntimeError("Required tool 'git' not found on PATH.")

    # 2. Global rules
    _step("Global Centaur T3 rules (Gemini / Claude / Codex / OMP)")
    if rules.sync_rules(check=check, profile=prof, repo_root=r_root, home=home_dir) != 0:
        issues.append("global rules drift")

    # 3. Cross-provider skills
    _step("Global skills (all installed providers)")
    if skills.sync_skills(check=check, repo_root=r_root, home=home_dir) != 0:
        issues.append("skills drift")

    # 4. Profile theme assets (only if profile has theme/ and ~/.t3/userdata exists)
    t3_userdata = home_dir / ".t3" / "userdata"
    theme_src_dir = (prof_dir / "theme") if prof_dir is not None else None
    if theme_src_dir is not None and theme_src_dir.is_dir() and t3_userdata.is_dir():
        themes_dst_dir = t3_userdata / "themes"
        _step(f"T3 Code theme assets ({themes_dst_dir})")
        for src in sorted(theme_src_dir.iterdir()):
            if not src.is_file():
                continue
            dst = themes_dst_dir / src.name
            if check:
                if dst.is_file() and _sha256(src) == _sha256(dst):
                    print(f"current   {dst}")
                else:
                    print(f"OUTDATED  {dst}")
                    issues.append(f"theme asset {src.name}")
            else:
                themes_dst_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                print(f"synced    {dst}")
    else:
        _step("T3 Code theme assets (skipped: no profile theme or ~/.t3/userdata)")

    # 5. Hindsight + Ollama + MCP
    if not skip_hindsight:
        _step(f"Hindsight concept-graph runtime ({h_root})")
        if h_exe.is_file():
            print(f"current   {h_exe}")
        elif check:
            print(f"MISSING   {h_exe}")
            issues.append("hindsight-api venv")
        else:
            if not has_uv:
                raise RuntimeError("uv is required to install Hindsight. Install uv or pass --skip-hindsight.")
            h_root.mkdir(parents=True, exist_ok=True)
            if not (h_root / "pyproject.toml").is_file():
                subprocess.run(["uv", "init", "--bare", "--python", "3.12"], cwd=str(h_root), check=True)
            subprocess.run(["uv", "add", "hindsight-api"], cwd=str(h_root), check=True)
            print(f"installed {h_exe}")

        _step(f"Local Ollama model ({model})")
        if not has_ollama:
            print("MISSING   Ollama not found (install from https://ollama.com)")
            if check:
                issues.append("ollama missing")
        else:
            ollama_up = hindsight.test_http_ok("http://127.0.0.1:11434/api/tags")
            if not ollama_up and not check:
                hindsight.ensure_ollama_running("16384")
                ollama_up = True

            if ollama_up:
                tags = _ollama_tags()
                if model in tags:
                    print(f"current   ollama/{model}")
                elif check:
                    print(f"MISSING   ollama/{model}")
                    issues.append(f"ollama model {model}")
                elif not skip_ollama_pull and ollama_exe:
                    print(f"pulling   ollama/{model}...")
                    subprocess.run([ollama_exe, "pull", model], check=True)
            elif check:
                print("DOWN      Ollama server not listening on 127.0.0.1:11434")
                issues.append("ollama server down")

        _step(f"MCP wiring across installed providers ({mcp_url})")
        if mcp.sync_mcp(check=check, url=mcp_url, home=home_dir) != 0:
            issues.append("mcp wiring drift")

        if not check and has_ollama:
            _step("Starting Hindsight API + MCP server")
            hindsight.run_hindsight(
                "start",
                model=model,
                bank=bank_name,
                port=port,
                toolchains_root=t_root,
                repo_root=r_root,
                home=home_dir,
            )
        elif check:
            _step("Hindsight live status")
            hindsight.run_hindsight(
                "status",
                model=model,
                bank=bank_name,
                port=port,
                toolchains_root=t_root,
                repo_root=r_root,
                home=home_dir,
            )
            if not hindsight.test_http_ok(health_url):
                issues.append(f"hindsight server down ({health_url})")

    print()
    if check:
        if issues:
            print(f"Bootstrap check found issues: {', '.join(issues)}")
            return 1
        print("==> All checks passed. Instance is fully synced.")
        return 0

    print("==> Bootstrap complete!")
    return 0
