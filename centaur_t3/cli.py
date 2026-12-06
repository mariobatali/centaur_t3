"""Unified CLI entrypoint for Centaur T3 (`uv run centaur ...`)."""

from __future__ import annotations

import argparse
import sys

from centaur_t3 import __version__, bootstrap, hindsight, mcp, rules, skills, sys1
from centaur_t3.paths import get_default_bank


def build_parser() -> argparse.ArgumentParser:
    default_bank = get_default_bank()
    ap = argparse.ArgumentParser(
        prog="centaur",
        description="Centaur T3 cross-platform control plane (Windows T3 Code + Linux/OMP)",
    )
    ap.add_argument("--version", action="version", version=f"centaur-t3 {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    # bootstrap
    p_boot = sub.add_parser("bootstrap", help="Install or audit the complete Centaur T3 setup")
    p_boot.add_argument("--check", action="store_true", help="Read-only audit (exit 1 on any drift/down service)")
    p_boot.add_argument("--profile", help="Machine profile override (e.g. example-windows, linux-server, core)")
    p_boot.add_argument("--skip-hindsight", action="store_true", help="Skip Hindsight/Ollama/MCP setup")
    p_boot.add_argument("--skip-ollama-pull", action="store_true", help="Do not pull Ollama model")
    p_boot.add_argument("--model", default="gemma4:12b")
    p_boot.add_argument("--bank", default=default_bank)
    p_boot.add_argument("--port", type=int, default=8888)

    # check (alias for bootstrap --check)
    p_chk = sub.add_parser("check", help="Alias for `centaur bootstrap --check`")
    p_chk.add_argument("--profile", help="Machine profile override")
    p_chk.add_argument("--skip-hindsight", action="store_true", help="Skip Hindsight/Ollama/MCP checks")
    p_chk.add_argument("--model", default="gemma4:12b")
    p_chk.add_argument("--bank", default=default_bank)
    p_chk.add_argument("--port", type=int, default=8888)

    # sync-rules
    p_rules = sub.add_parser("sync-rules", help="Compose and install global rules into provider files")
    p_rules.add_argument("--check", action="store_true", help="Check for drift without writing")
    p_rules.add_argument("--profile", help="Machine profile override")

    # sync-skills
    p_skills = sub.add_parser("sync-skills", help="Install, update, or verify global skills")
    p_skills.add_argument("--check", action="store_true", help="Check for drift without writing")
    p_skills.add_argument("--update", action="store_true", help="Fast-forward pull upstream git skills")

    # sync-mcp
    p_mcp = sub.add_parser("sync-mcp", help="Wire Hindsight MCP across installed providers")
    p_mcp.add_argument("--check", action="store_true", help="Check for drift without writing")
    p_mcp.add_argument("--url", default=f"http://127.0.0.1:8888/mcp/{default_bank}/")

    # hindsight
    p_hs = sub.add_parser("hindsight", help="Manage local Hindsight concept-graph server")
    p_hs.add_argument("action", choices=["start", "stop", "status", "ui"])
    p_hs.add_argument("--model", default="gemma4:12b")
    p_hs.add_argument("--bank", default=default_bank)
    p_hs.add_argument("--port", type=int, default=8888)
    p_hs.add_argument("--ui-port", type=int, default=9999)
    p_hs.add_argument("--observations-threshold", type=int, default=200)

    # sys1 (pass-through to sys1.main)
    sub.add_parser("sys1", help="Run local multimodal System-1 decision engine", add_help=False)

    return ap


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "sys1":
        sys.argv = ["centaur sys1", *raw_argv[1:]]
        try:
            sys1.main()
            return 0
        except SystemExit as exc:
            return int(exc.code) if isinstance(exc.code, int) else 1

    ap = build_parser()
    args = ap.parse_args(raw_argv)

    if args.command == "bootstrap":
        return bootstrap.run_bootstrap(
            check=args.check,
            profile=args.profile,
            skip_hindsight=args.skip_hindsight,
            skip_ollama_pull=args.skip_ollama_pull,
            model=args.model,
            bank=args.bank,
            port=args.port,
        )
    if args.command == "check":
        return bootstrap.run_bootstrap(
            check=True,
            profile=args.profile,
            skip_hindsight=args.skip_hindsight,
            model=args.model,
            bank=args.bank,
            port=args.port,
        )
    if args.command == "sync-rules":
        return rules.sync_rules(check=args.check, profile=args.profile)
    if args.command == "sync-skills":
        return skills.sync_skills(check=args.check, update=args.update)
    if args.command == "sync-mcp":
        return mcp.sync_mcp(check=args.check, url=args.url)
    if args.command == "hindsight":
        return hindsight.run_hindsight(
            action=args.action,
            model=args.model,
            bank=args.bank,
            port=args.port,
            ui_port=args.ui_port,
            observations_threshold=args.observations_threshold,
        )

    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
