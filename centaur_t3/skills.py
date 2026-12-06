"""Cross-provider skill installer and drift checker."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

from centaur_t3.paths import (
    expand_home_path,
    get_home,
    get_repo_root,
    get_toolchains_root,
    omp_installed,
)

FRONTMATTER_NAME_RE = re.compile(r'^name:\s*"?([^"\r\n]+)"?\s*$', re.MULTILINE)


def _norm_path(p: Path | str) -> str:
    s = str(Path(p).resolve())
    if s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normcase(s.rstrip("\\/"))


def _is_link_or_junction(path: Path) -> bool:
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    if isjunction and isjunction(path):
        return True
    if os.name == "nt":
        try:
            attributes = os.lstat(path).st_file_attributes
        except FileNotFoundError:
            return False
        return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return False


def _read_link_target(path: Path) -> str | None:
    try:
        raw = os.readlink(path)
    except OSError:
        return None
    if raw.startswith("\\\\?\\"):
        raw = raw[4:]
    return _norm_path(raw)


def unlink_non_recursive(path: Path) -> None:
    """Remove a symlink or Windows directory junction without touching its target."""
    if os.path.islink(path):
        path.unlink()
    elif _is_link_or_junction(path):
        os.rmdir(path)
    else:
        raise RuntimeError(
            f"Refusing to overwrite non-junction/non-symlink directory at {path}. Remove or move it manually first."
        )


def _create_link(link_path: Path, target: Path) -> None:
    if os.name == "nt":
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path), str(target)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"mklink /J failed for {link_path}: {res.stderr.strip() or res.stdout.strip()}")
    else:
        os.symlink(target, link_path, target_is_directory=True)


def check_not_linked_worktree(repo_root: Path) -> None:
    """Refuse to repoint machine-wide skill links from a temporary linked git worktree."""
    git_dir_res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--path-format=absolute", "--git-dir"],
        capture_output=True,
        text=True,
    )
    common_dir_res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
    )
    if git_dir_res.returncode == 0 and common_dir_res.returncode == 0:
        gd = _norm_path(git_dir_res.stdout.strip())
        cd = _norm_path(common_dir_res.stdout.strip())
        if gd and cd and gd != cd:
            raise RuntimeError(
                f"Refusing to run sync-skills from a linked worktree ({repo_root}). "
                "Run it from the primary t3_orchestration checkout so machine-wide skill links never point into a temporary worktree."
            )


def _resolve_repos_root(manifest: dict, repo_root: Path) -> Path:
    if os.environ.get("CENTAUR_TOOLCHAINS_ROOT"):
        return (get_toolchains_root(repo_root) / "skills" / "_repos").resolve()
    raw = str(manifest.get("reposRoot", "../_toolchains/skills/_repos")).replace("\\", "/")
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (repo_root / p).resolve()


def sync_skills(
    check: bool = False,
    update: bool = False,
    repo_root: Path | None = None,
    home: Path | None = None,
    guard_worktree: bool = True,
) -> int:
    """Install, update, or verify all skills from core/skills.json."""
    r_root = (repo_root or get_repo_root()).resolve()
    home_dir = home or get_home()

    out_of_date = False
    if guard_worktree:
        try:
            check_not_linked_worktree(r_root)
        except FileNotFoundError:
            if not check:
                raise
            print("MISSING   git not found on PATH (cannot verify skill checkout)")
            out_of_date = True

    manifest_path = r_root / "core" / "skills.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    repos_root = _resolve_repos_root(manifest, r_root)

    target_roots = [expand_home_path(t, home_dir) for t in manifest.get("targets", [])]
    omp_target = manifest.get("ompTarget", "~/.omp/agent/skills")
    if omp_target and omp_installed(home_dir):
        target_roots.append(expand_home_path(omp_target, home_dir))

    if not check:
        repos_root.mkdir(parents=True, exist_ok=True)

    for skill in manifest.get("skills", []):
        name = skill["name"]
        skill_type = skill.get("type", "git")

        if skill_type == "local":
            raw_local = skill["localPath"].replace("\\", "/")
            p = Path(raw_local)
            skill_src = p if p.is_absolute() else (r_root / p)
            if not skill_src.is_dir():
                if check:
                    print(f"MISSING   local skill {name} -> {skill_src}")
                    out_of_date = True
                    continue
                raise FileNotFoundError(f"Local skill directory not found: {skill_src}")
        elif skill_type == "git":
            repo_path = repos_root / skill["repoDir"]
            subpath = skill.get("subpath", ".")
            skill_src = (
                repo_path.joinpath(*[part for part in subpath.replace("\\", "/").split("/") if part])
                if subpath and subpath != "."
                else repo_path
            )
            if not repo_path.exists():
                if check:
                    print(f"MISSING   repo {name} -> {repo_path}")
                    out_of_date = True
                    continue
                print(f"cloning   {name} ({skill['repo']})...")
                res = subprocess.run(
                    ["git", "clone", "--depth", "1", "--branch", skill["branch"], skill["repo"], str(repo_path)],
                    capture_output=True,
                    text=True,
                )
                if res.returncode != 0:
                    raise RuntimeError(f"git clone failed for {name}: {res.stderr.strip()}")
            elif update and not check:
                print(f"updating  {name}...")
                res = subprocess.run(["git", "-C", str(repo_path), "pull", "--ff-only"], capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(f"git pull failed for {name}: {res.stderr.strip()}")
        else:
            raise ValueError(f"Unsupported skill type '{skill_type}' for {name}")

        skill_md = skill_src / "SKILL.md"
        if not skill_md.is_file():
            if check:
                print(f"INVALID   missing SKILL.md at {skill_src}")
                out_of_date = True
                continue
            raise FileNotFoundError(f"SKILL.md not found at {skill_src}")

        head = "\n".join(skill_md.read_text(encoding="utf-8").splitlines()[:20])
        m = FRONTMATTER_NAME_RE.search(head)
        if m:
            declared = m.group(1).strip()
            if declared != name:
                if check:
                    print(f"MISMATCH  {skill_md} declares name '{declared}', manifest expects '{name}'")
                    out_of_date = True
                    continue
                raise ValueError(f"SKILL.md name '{declared}' does not match manifest name '{name}'")

        expected_norm = _norm_path(skill_src)
        expected_resolved = skill_src.resolve()

        for target_root in target_roots:
            link_path = target_root / name
            if link_path.exists() or _is_link_or_junction(link_path):
                is_link = _is_link_or_junction(link_path)
                cur_norm = _read_link_target(link_path) if is_link else ""
                if is_link and cur_norm == expected_norm:
                    print(f"current   {link_path}")
                    continue
                if check:
                    print(f"DRIFT     {link_path} (points to '{cur_norm}', expected '{expected_norm}')")
                    out_of_date = True
                    continue
                unlink_non_recursive(link_path)
            elif check:
                print(f"MISSING   {link_path}")
                out_of_date = True
                continue

            target_root.mkdir(parents=True, exist_ok=True)
            _create_link(link_path, expected_resolved)
            print(f"linked    {link_path} -> {expected_resolved}")

    return 1 if (check and out_of_date) else 0
