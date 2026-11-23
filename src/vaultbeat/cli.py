"""Command line: `vaultbeat run`, `vaultbeat auth x`, `vaultbeat init-vault`."""
from __future__ import annotations

import argparse
import json
import shutil
from importlib import resources
from pathlib import Path

from .config import load_config


def cmd_run(args) -> None:
    from .pipeline import run

    cfg = load_config(args.config, vault_path=args.vault)
    report = run(cfg, enrich=False if args.no_enrich else None)
    print(json.dumps(report, ensure_ascii=False))


def cmd_auth(args) -> None:
    if args.provider != "x":
        raise SystemExit("only `x` is supported for now")
    from .oauth_x import run_auth_flow

    run_auth_flow(args.out, port=args.port)


def cmd_init_vault(args) -> None:
    """Copy the agent-facing templates (AGENTS.md, About-Me/...) into a vault without overwriting."""
    dest = Path(args.path).expanduser()
    src = resources.files("vaultbeat") / "templates" / "vault"
    created, skipped = [], []

    def walk(node, rel: Path):
        for child in node.iterdir():
            r = rel / child.name
            if child.is_dir():
                walk(child, r)
                continue
            target = dest / r
            if target.exists():
                skipped.append(str(r))
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with resources.as_file(child) as f:
                shutil.copyfile(f, target)
            created.append(str(r))

    walk(src, Path())
    print(f"created: {created}\nskipped (already exist): {skipped}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="vaultbeat")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run one heartbeat")
    r.add_argument("--config", help="path to vaultbeat.yaml")
    r.add_argument("--vault", help="override vault_path")
    r.add_argument("--no-enrich", action="store_true", help="do not fetch linked pages")
    r.set_defaults(func=cmd_run)

    a = sub.add_parser("auth", help="one-time OAuth to get a refresh token")
    a.add_argument("provider", choices=["x"])
    a.add_argument("--out", default="x_refresh.token")
    a.add_argument("--port", type=int, default=8765)
    a.set_defaults(func=cmd_auth)

    i = sub.add_parser("init-vault", help="add AGENTS.md and About-Me templates to a vault")
    i.add_argument("path")
    i.set_defaults(func=cmd_init_vault)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
