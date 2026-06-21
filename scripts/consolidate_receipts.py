#!/usr/bin/env python3
"""Consolidate receipt source files into a selected output format."""

from __future__ import annotations

import argparse
from pathlib import Path

import convert_eml
import copy_all_outputs
import rename_converted_html
import render_html_to_png


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EML_INPUT_DIR = PROJECT_ROOT / "source_receipts" / "emls"
DEFAULT_PNG_INPUT_DIR = PROJECT_ROOT / "source_receipts" / "pngs"
DEFAULT_HTML_INTERMEDIATE_DIR = PROJECT_ROOT / "intermediate_files" / "htmls_from_emls"
DEFAULT_EML_PNG_INTERMEDIATE_DIR = PROJECT_ROOT / "intermediate_files" / "png_from_emls"
DEFAULT_PNG_OUTPUT_DIR = PROJECT_ROOT / "output" / "pngs_all"


def consolidate_png(args: argparse.Namespace) -> tuple[list[Path], list[Path], list[Path]]:
    eml_input_dir = args.eml_input_dir.expanduser().resolve()
    png_input_dir = args.png_input_dir.expanduser().resolve()
    html_dir = args.html_intermediate_dir.expanduser().resolve()
    eml_png_dir = args.eml_png_intermediate_dir.expanduser().resolve()
    png_output_dir = args.output_dir.expanduser().resolve()

    for input_dir in (eml_input_dir, png_input_dir):
        if not input_dir.is_dir():
            raise SystemExit(f"Input directory does not exist: {input_dir}")

    converted_html, skipped_emls = convert_eml.convert_all(eml_input_dir, html_dir)
    rename_converted_html.rename_by_paid_date(html_dir, overwrite=True)

    chrome_path = render_html_to_png.find_chrome(args.chrome_path)
    rendered_eml_pngs = render_html_to_png.render_all(
        input_dir=html_dir,
        output_dir=eml_png_dir,
        chrome_path=chrome_path,
        width=args.width,
        timeout_seconds=args.timeout,
    )

    copied_outputs = copy_all_outputs.copy_outputs_for_format(
        converted_dir=eml_png_dir,
        source_dir=png_input_dir,
        output_dir=png_output_dir,
        suffix="png",
        overwrite=args.overwrite,
    )

    if skipped_emls:
        print(f"Skipped {len(skipped_emls)} EML file(s) without an HTML body:")
        for path in skipped_emls:
            print(f"  - {path.name}")

    print(f"Converted {len(converted_html)} EML file(s) to HTML in {html_dir}")
    print(f"Rendered {len(rendered_eml_pngs)} email receipt PNG file(s) in {eml_png_dir}")
    print(f"Copied {len(copied_outputs)} PNG file(s) to {png_output_dir}")
    return converted_html, [path for path, _, _ in rendered_eml_pngs], copied_outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Consolidate receipt files into one output format."
    )
    parser.add_argument(
        "--format",
        choices=("png",),
        default="png",
        help="Output format to create. Default: png",
    )
    parser.add_argument(
        "--eml-input-dir",
        type=Path,
        default=DEFAULT_EML_INPUT_DIR,
        help=f"Directory containing source .eml receipts. Default: {DEFAULT_EML_INPUT_DIR}",
    )
    parser.add_argument(
        "--png-input-dir",
        type=Path,
        default=DEFAULT_PNG_INPUT_DIR,
        help=f"Directory containing source .png receipts. Default: {DEFAULT_PNG_INPUT_DIR}",
    )
    parser.add_argument(
        "--html-intermediate-dir",
        type=Path,
        default=DEFAULT_HTML_INTERMEDIATE_DIR,
        help=f"Directory for HTML extracted from EML files. Default: {DEFAULT_HTML_INTERMEDIATE_DIR}",
    )
    parser.add_argument(
        "--eml-png-intermediate-dir",
        type=Path,
        default=DEFAULT_EML_PNG_INTERMEDIATE_DIR,
        help=f"Directory for PNGs rendered from EML HTML. Default: {DEFAULT_EML_PNG_INTERMEDIATE_DIR}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_PNG_OUTPUT_DIR,
        help=f"Directory for consolidated output PNGs. Default: {DEFAULT_PNG_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--chrome-path",
        type=Path,
        help="Path to a Chrome or Chromium executable.",
    )
    parser.add_argument(
        "--width",
        type=int,
        help="Rendered email PNG viewport width. Default: Chrome's headless PNG width.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Per-file render timeout in seconds. Default: 30",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing files in the output directory.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.format == "png":
        _, _, copied_outputs = consolidate_png(args)
        return 0 if copied_outputs else 1

    raise SystemExit(f"Unsupported output format: {args.format}")


if __name__ == "__main__":
    raise SystemExit(main())
