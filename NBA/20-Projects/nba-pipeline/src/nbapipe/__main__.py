"""Command line: python -m nbapipe run [--dry-run] (see ../../README.md)."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import VERSION, quick, settings
from .run import NOTHING_NEW, Options, run

PROJECT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nbapipe", description="Update the published NBA tables.")
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("run", help="download, calculate, check and publish")
    p.add_argument("--dry-run", action="store_true", help="do everything except publish")
    p.add_argument("--if-new", action="store_true", help="stop at once when the source has nothing new")
    p.add_argument("--allow-fewer", action="store_true",
                   help="publish although games disappeared since the last update (skips No shrinking)")
    p.add_argument("--data", type=Path, default=PROJECT / "data", help="published folder")
    p.add_argument("--config", type=Path, default=PROJECT / "config", help="settings folder")
    p.add_argument("--raw", type=Path, help="keep the downloaded files in this folder (never commit them)")
    p.add_argument("--offline", action="store_true", help="use the files already in --raw")
    p.add_argument("--today", type=date.fromisoformat, help="update date, YYYY-MM-DD (default: today, US Eastern)")
    a = parser.parse_args(argv)
    if a.offline and not a.raw:
        parser.error("--offline needs --raw")
    today = a.today or datetime.now(ZoneInfo("America/New_York")).date()
    if a.if_new:
        why = quick.why_update(a.data, today)
        if not why:
            print("Nothing new at the source since the last update, so nothing was downloaded.")
            return NOTHING_NEW
        print(f"NOTE  Update needed: {why}")
    try:
        result = run(Options(a.data, a.config, today, a.raw, a.offline, a.dry_run, a.allow_fewer))
    except settings.ConfigError as e:
        print(f"SETTINGS  {e}\nNothing was published.")
        return 4
    print("\n".join(result.checks.lines()))
    if result.changed:
        print(f"Changed files: {', '.join(result.changed)}")
    print(result.message)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
