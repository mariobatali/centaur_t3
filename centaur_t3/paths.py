"""OS-agnostic path, toolchain, and profile resolution for Centaur T3."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def get_repo_root() -> Path:
    """Return the root directory of the t3_orchestration repository."""
    return Path(__file__).resolve().parent.parent


def get_workspace_root(repo_root: Path | None = None) -> Path:
    """Return the parent workspace directory containing t3_orchestration."""
    root = repo_root or get_repo_root()
    return root.resolve().parent


def get_toolchains_root(repo_root: Path | None = None) -> Path:
    """Resolve the toolchains directory from env override or ../_toolchains."""
    env_val = os.environ.get("CENTAUR_TOOLCHAINS_ROOT")
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (get_workspace_root(repo_root) / "_toolchains").resolve()


def get_default_bank() -> str:
    """Return the default Hindsight memory bank from env or 'centaur'."""
    return os.environ.get("CENTAUR_HINDSIGHT_BANK", "").strip() or "centaur"


def get_home() -> Path:
    """Return the current user's home directory."""
    return Path.home()


def detect_profile(
    explicit: str | None = None,
    repo_root: Path | None = None,
    home: Path | None = None,
) -> str:
    """Auto-detect the active machine profile.

    Precedence:
      1. explicit argument
      2. CENTAUR_PROFILE environment variable
      3. ~/.centaur_t3_profile file
      4. Auto-detect: 'linux-server' on Linux if present,
         'example-windows' on Windows if present, else 'core'
    """
    if explicit and explicit.strip():
        return explicit.strip()

    env_profile = os.environ.get("CENTAUR_PROFILE", "").strip()
    if env_profile:
        return env_profile

    home_dir = home or get_home()
    saved_file = home_dir / ".centaur_t3_profile"
    if saved_file.is_file():
        saved = saved_file.read_text(encoding="utf-8").strip()
        if saved:
            return saved

    r_root = repo_root or get_repo_root()
    if sys.platform.startswith("linux"):
        if get_profile_dir("linux-server", repo_root=r_root) is not None:
            return "linux-server"
    if os.name == "nt" or sys.platform.startswith("win"):
        if get_profile_dir("example-windows", repo_root=r_root) is not None:
            return "example-windows"
    return "core"


def get_profile_dir(profile: str, repo_root: Path | None = None) -> Path | None:
    """Return the profile directory if it exists and is not 'core'.

    Lookup order:
      1. $CENTAUR_PROFILES_DIR/<profile> (if env var set)
      2. <repo_root>/profiles.local/<profile> (gitignored local overrides)
      3. <repo_root>/profiles/<profile> (built-in templates)
    """
    if not profile or profile == "core":
        return None
    ext_dir = os.environ.get("CENTAUR_PROFILES_DIR", "").strip()
    if ext_dir:
        p_ext = Path(ext_dir).expanduser() / profile
        if p_ext.is_dir():
            return p_ext.resolve()
    r_root = repo_root or get_repo_root()
    p_local = r_root / "profiles.local" / profile
    if p_local.is_dir():
        return p_local
    p_dir = r_root / "profiles" / profile
    return p_dir if p_dir.is_dir() else None


def omp_installed(home: Path | None = None) -> bool:
    """Return True if oh-my-pi (~/.omp or `omp` binary) is present."""
    home_dir = home or get_home()
    if (home_dir / ".omp").exists():
        return True
    return shutil.which("omp") is not None


def expand_home_path(raw: str, home: Path | None = None) -> Path:
    """Expand a leading ~/ or ~\\ against the given home directory."""
    home_dir = home or get_home()
    if raw.startswith("~/") or raw.startswith("~\\"):
        rel = raw[2:].replace("\\", "/")
        return home_dir.joinpath(*[p for p in rel.split("/") if p])
    return Path(raw).expanduser()
