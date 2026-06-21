#!/usr/bin/env python3
"""Copy converted files and already-matching source files into output/<format>_all."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PNG_CONVERTED_DIR = PROJECT_ROOT / "intermediate_files" / "png_from_emls"
DEFAULT_PNG_SOURCE_DIR = PROJECT_ROOT / "source_receipts" / "pngs"
DEFAULT_PNG_OUTPUT_DIR = PROJECT_ROOT / "output" / "pngs_all"


def non_conflicting_path(output_path: Path, label: str) -> Path:
    labeled_path = output_path.with_name(f"{output_path.stem}-{label}{output_path.suffix}")
    if not labeled_path.exists():
        return labeled_path

    counter = 2
    while True:
        candidate = output_path.with_name(
            f"{output_path.stem}-{label}-{counter}{output_path.suffix}"
        )
        if not candidate.exists():
            return candidate
        counter += 1


def copy_files(
    source_dir: Path,
    output_dir: Path,
    suffix: str,
    label: str,
    overwrite: bool,
) -> list[Path]:
    if not source_dir.is_dir():
        raise SystemExit(f"Input directory does not exist: {source_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []

    for source_path in sorted(source_dir.glob(f"*.{suffix}")):
        output_path = output_dir / source_path.name
        if output_path.exists() and not overwrite:
            output_path = non_conflicting_path(output_path, label)
        shutil.copy2(source_path, output_path)
        copied.append(output_path)

    return copied


def copy_outputs_for_format(
    converted_dir: Path,
    source_dir: Path,
    output_dir: Path,
    suffix: str,
    overwrite: bool,
) -> list[Path]:
    copied = copy_files(converted_dir, output_dir, suffix, "converted", overwrite)
    copied.extend(copy_files(source_dir, output_dir, suffix, "source", overwrite))
    return copied


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Copy converted outputs and matching source files into output/<format>_all."
    )
    parser.add_argument(
        "--format",
        choices=("png",),
        default="png",
        help="Output format to collect. Default: png",
    )
    parser.add_argument(
        "--converted-dir",
        type=Path,
        default=DEFAULT_PNG_CONVERTED_DIR,
        help=f"Directory containing converted PNG files. Default: {DEFAULT_PNG_CONVERTED_DIR}",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_PNG_SOURCE_DIR,
        help=f"Directory containing source PNG files. Default: {DEFAULT_PNG_SOURCE_DIR}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_PNG_OUTPUT_DIR,
        help=f"Directory for all PNG outputs. Default: {DEFAULT_PNG_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace files in the output directory when names match.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    suffix = args.format
    copied = copy_outputs_for_format(
        converted_dir=args.converted_dir.expanduser().resolve(),
        source_dir=args.source_dir.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        suffix=suffix,
        overwrite=args.overwrite,
    )

    print(f"Copied {len(copied)} {suffix.upper()} file(s) to {args.output_dir}")
    for path in copied:
        print(f"  {path.name}")
    return 0 if copied else 1


if __name__ == "__main__":
    raise SystemExit(main())
