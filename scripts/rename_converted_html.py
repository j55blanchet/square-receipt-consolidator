#!/usr/bin/env python3
"""Rename converted invoice HTML files by their paid date."""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "intermediate_files" / "htmls_from_emls"
PAID_DATE_RE = re.compile(
    r"Paid with .*? on ([A-Z][a-z]+ \d{1,2}, \d{4}) at ",
    re.DOTALL,
)


def paid_date_filename(html: str) -> str | None:
    match = PAID_DATE_RE.search(html)
    if not match:
        return None

    paid_date = datetime.strptime(match.group(1), "%B %d, %Y").date()
    return f"{paid_date:%Y-%m-%d}.html"


def planned_renames(
    output_dir: Path,
    overwrite: bool = False,
) -> tuple[list[tuple[Path, Path]], list[Path]]:
    renames: list[tuple[Path, Path]] = []
    skipped: list[Path] = []
    seen_targets: dict[Path, Path] = {}

    for html_path in sorted(output_dir.glob("*.html")):
        target_name = paid_date_filename(html_path.read_text(encoding="utf-8"))
        if target_name is None:
            skipped.append(html_path)
            continue

        target_path = output_dir / target_name
        if html_path == target_path:
            continue

        if target_path in seen_targets:
            raise SystemExit(
                "Multiple files resolve to the same paid date target: "
                f"{seen_targets[target_path]} and {html_path} -> {target_path}"
            )
        if target_path.exists() and not overwrite:
            raise SystemExit(f"Refusing to overwrite existing file: {target_path}")

        seen_targets[target_path] = html_path
        renames.append((html_path, target_path))

    return renames, skipped


def rename_by_paid_date(
    output_dir: Path,
    overwrite: bool = False,
) -> tuple[list[tuple[Path, Path]], list[Path]]:
    renames, skipped = planned_renames(output_dir, overwrite)
    for source, target in renames:
        source.rename(target)
    return renames, skipped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rename converted invoice HTML files to yyyy-mm-dd.html."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory containing converted .html files. Default: {DEFAULT_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned renames without changing files.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing files when a paid-date target already exists.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()

    if not output_dir.is_dir():
        raise SystemExit(f"Output directory does not exist: {output_dir}")

    if args.dry_run:
        renames, skipped = planned_renames(output_dir, args.overwrite)
    else:
        renames, skipped = rename_by_paid_date(output_dir, args.overwrite)

    action = "Would rename" if args.dry_run else "Renamed"
    print(f"{action} {len(renames)} file(s) in {output_dir}")
    for source, target in renames:
        print(f"  {source.name} -> {target.name}")

    if skipped:
        print(f"Skipped {len(skipped)} file(s) without a paid date:")
        for path in skipped:
            print(f"  - {path.name}")

    return 0 if renames or not skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
