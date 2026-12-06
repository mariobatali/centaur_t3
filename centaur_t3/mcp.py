"""Cross-provider Hindsight Streamable HTTP MCP wiring."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from centaur_t3.paths import get_home, omp_installed


def _norm_url(url: str) -> str:
    return url.rstrip("/")


def _sync_json_mcp(
    path: Path,
    url: str,
    label: str,
    check: bool,
    extra_fields: dict[str, str] | None = None,
) -> bool:
    """Sync a JSON config with mcpServers.hindsight.url. Returns True if drift detected in check mode."""
    norm = _norm_url(url)
    data: dict = {}
    if path.is_file() and path.stat().st_size > 0:
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            data = json.loads(raw)

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    cur_entry = servers.get("hindsight")
    cur_url = str(cur_entry.get("url", "")) if isinstance(cur_entry, dict) else ""

    if _norm_url(cur_url) == norm:
        print(f"current   {label} ({path})")
        return False
    if check:
        print(f"OUTDATED  {label} ({path} -> '{cur_url}')")
        return True

    entry = {"url": url}
    if extra_fields:
        entry.update(extra_fields)
    servers["hindsight"] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"updated   {label} ({path})")
    return False


def _sync_codex_toml(path: Path, url: str, check: bool, use_cli: bool) -> bool:
    """Sync [mcp_servers.hindsight] in ~/.codex/config.toml. Returns True if drift detected."""
    norm = _norm_url(url)
    toml_text = path.read_text(encoding="utf-8") if path.is_file() else ""
    section_re = re.compile(r"(?ms)^\[mcp_servers\.hindsight\]\s*\n.*?(?=^\[|\Z)")
    url_re = re.compile(r'(?ms)\[mcp_servers\.hindsight\][^\[]*url\s*=\s*"([^"]+)"')

    m = url_re.search(toml_text)
    if m and _norm_url(m.group(1)) == norm:
        print(f"current   Codex MCP ({path})")
        return False
    if check:
        print(f"OUTDATED  Codex MCP ({path})")
        return True

    if use_cli and shutil.which("codex"):
        subprocess.run(["codex", "mcp", "remove", "hindsight"], check=False, capture_output=True)
        res = subprocess.run(["codex", "mcp", "add", "hindsight", "--url", url], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"codex mcp add failed: {res.stderr.strip()}")
        print(f"updated   Codex MCP ({path})")
        return False

    new_section = f'[mcp_servers.hindsight]\nurl = "{url}"\n'
    if section_re.search(toml_text):
        new_text = section_re.sub(lambda _m: new_section, toml_text)
    elif toml_text.strip():
        new_text = toml_text.rstrip() + "\n\n" + new_section
    else:
        new_text = new_section
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_text, encoding="utf-8", newline="\n")
    print(f"updated   Codex MCP ({path})")
    return False


def sync_mcp(
    check: bool = False,
    url: str | None = None,
    home: Path | None = None,
    use_cli: bool = True,
) -> int:
    """Register or verify Hindsight MCP across Antigravity, Claude, Codex, and OMP."""
    from centaur_t3.paths import get_default_bank

    url = url or f"http://127.0.0.1:8888/mcp/{get_default_bank()}/"
    home_dir = home or get_home()
    out_of_date = False

    # 1. Antigravity (~/.gemini/config/mcp_config.json) — always writable
    gem_cfg = home_dir / ".gemini" / "config" / "mcp_config.json"
    if _sync_json_mcp(gem_cfg, url, "Antigravity MCP", check):
        out_of_date = True

    # 2. Claude Code (~/.claude.json)
    claude_cmd = shutil.which("claude") if use_cli else None
    claude_json = home_dir / ".claude.json"
    if not claude_cmd and not claude_json.is_file():
        print("skipped   Claude MCP (claude CLI and ~/.claude.json not present)")
    else:
        cur_url = ""
        if claude_json.is_file() and claude_json.stat().st_size > 0:
            cj = json.loads(claude_json.read_text(encoding="utf-8"))
            entry = (cj.get("mcpServers") or {}).get("hindsight")
            if isinstance(entry, dict):
                cur_url = str(entry.get("url", ""))
        if _norm_url(cur_url) == _norm_url(url):
            print(f"current   Claude MCP ({claude_json})")
        elif check:
            print(f"OUTDATED  Claude MCP ({claude_json} -> '{cur_url}')")
            out_of_date = True
        elif claude_cmd:
            subprocess.run(["claude", "mcp", "remove", "--scope", "user", "hindsight"], check=False, capture_output=True)
            res = subprocess.run(
                ["claude", "mcp", "add", "--scope", "user", "--transport", "http", "hindsight", url],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                raise RuntimeError(f"claude mcp add failed: {res.stderr.strip()}")
            print(f"updated   Claude MCP ({claude_json})")
        else:
            _sync_json_mcp(claude_json, url, "Claude MCP", False)

    # 3. Codex (~/.codex/config.toml)
    codex_cmd = shutil.which("codex") if use_cli else None
    codex_toml = home_dir / ".codex" / "config.toml"
    if not codex_cmd and not codex_toml.is_file():
        print("skipped   Codex MCP (codex CLI and ~/.codex/config.toml not present)")
    else:
        if _sync_codex_toml(codex_toml, url, check, use_cli=use_cli):
            out_of_date = True

    # 4. OMP / oh-my-pi (~/.omp/agent/mcp.json)
    if not omp_installed(home_dir):
        print("skipped   OMP MCP (~/.omp and omp CLI not present)")
    else:
        omp_mcp = home_dir / ".omp" / "agent" / "mcp.json"
        if _sync_json_mcp(omp_mcp, url, "OMP MCP", check, extra_fields={"type": "http"}):
            out_of_date = True

    return 1 if (check and out_of_date) else 0
