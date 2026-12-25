"""python -m nbaworkbook --out FILE: write the workbook."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import FILE_NAME
from .package import add_queries
from .queries import PIPELINE, queries
from .sheets import Book


def build(out: Path, branch: str = "main", pipeline: Path = PIPELINE) -> None:
    found = queries(branch, pipeline)
    out.parent.mkdir(parents=True, exist_ok=True)
    Book(out, found)
    add_queries(out, found)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m nbaworkbook", description="Write the NBA-Analysis workbook. It holds no data.")
    parser.add_argument("--out", type=Path, default=PIPELINE.parents[1] / "30-Deliverables" / FILE_NAME)
    parser.add_argument("--branch", default="main", help="the branch the queries read (for tests)")
    args = parser.parse_args()
    build(args.out, args.branch)
    print(f"Wrote {args.out.name}, {args.out.stat().st_size:,} bytes")
