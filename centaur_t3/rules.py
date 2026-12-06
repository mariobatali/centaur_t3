"""Cross-provider global rules composer and installer."""

from __future__ import annotations

import re
from pathlib import Path

from centaur_t3.paths import (
    detect_profile,
    get_home,
    get_profile_dir,
    get_repo_root,
    get_toolchains_root,
    get_workspace_root,
    omp_installed,
)

MARKER_PATTERN = re.compile(
    r"<!--\s*(?:T3_FLOW|CENTAUR_T3):BEGIN.*?<!--\s*(?:T3_FLOW|CENTAUR_T3):END\s*-->",
    re.DOTALL,
)


def compose_rules(
    profile: str | None = None,
    repo_root: Path | None = None,
    home: Path | None = None,
) -> tuple[str, str]:
    """Compose core/FLOW.md + optional profile overlay.md with resolved variables.

    Returns (resolved_profile_name, full_marker_block).
    """
    r_root = (repo_root or get_repo_root()).resolve()
    home_dir = home or get_home()
    prof = detect_profile(profile, repo_root=r_root, home=home_dir)

    flow_path = r_root / "core" / "FLOW.md"
    if not flow_path.is_file():
        raise FileNotFoundError(f"Missing core rules file: {flow_path}")

    parts = [flow_path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip()]
    prof_dir = get_profile_dir(prof, repo_root=r_root)
    if prof_dir is not None:
        overlay_path = prof_dir / "overlay.md"
        if overlay_path.is_file():
            parts.append(overlay_path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip())

    workspace_root = str(get_workspace_root(r_root))
    toolchains_root = str(get_toolchains_root(r_root))
    profile_dir_str = str(prof_dir) if prof_dir is not None else str(r_root / "core")

    body = "\n\n".join(parts)
    body = (
        body.replace("{{WORKSPACE_ROOT}}", workspace_root)
        .replace("{{TOOLCHAINS_ROOT}}", toolchains_root)
        .replace("{{PROFILE_DIR}}", profile_dir_str)
    )

    begin = (
        f"<!-- CENTAUR_T3:BEGIN generated from centaur_t3 (profile: {prof}); "
        f"edit core/FLOW.md or profiles/{prof}/overlay.md, then run uv run centaur sync-rules -->"
    )
    end = "<!-- CENTAUR_T3:END -->"
    block = f"{begin}\n{body}\n{end}"
    return prof, block


def get_rule_targets(home: Path | None = None) -> list[Path]:
    """Return the user-level rule files, including OMP when installed."""
    home_dir = home or get_home()
    targets = [
        home_dir / ".claude" / "CLAUDE.md",
        home_dir / ".gemini" / "GEMINI.md",
        home_dir / ".codex" / "AGENTS.md",
    ]
    if omp_installed(home_dir):
        targets.append(home_dir / ".omp" / "agent" / "AGENTS.md")
    return targets


def apply_marker_block(existing: str, block: str) -> str:
    """Replace existing T3_FLOW or CENTAUR_T3 marker block, or append cleanly."""
    normalized = existing.replace("\r\n", "\n")
    if MARKER_PATTERN.search(normalized):
        return MARKER_PATTERN.sub(lambda _m: block, normalized)
    if normalized.strip():
        return normalized.rstrip() + "\n\n" + block + "\n"
    return block + "\n"


def sync_rules(
    check: bool = False,
    profile: str | None = None,
    repo_root: Path | None = None,
    home: Path | None = None,
) -> int:
    """Install or check composed rules across all provider rule files.

    Returns 0 if all targets are current/updated, 1 if check=True and any target drifted.
    """
    prof, block = compose_rules(profile=profile, repo_root=repo_root, home=home)
    out_of_date = False

    for target in get_rule_targets(home=home):
        old = target.read_text(encoding="utf-8").replace("\r\n", "\n") if target.is_file() else ""
        new = apply_marker_block(old, block)
        if new == old:
            print(f"current   {target} (profile: {prof})")
            continue
        if check:
            print(f"OUTDATED  {target} (profile: {prof})")
            out_of_date = True
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new, encoding="utf-8", newline="\n")
        print(f"updated   {target} (profile: {prof})")

    return 1 if (check and out_of_date) else 0
