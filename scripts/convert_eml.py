#!/usr/bin/env python3
"""Extract HTML bodies from EML receipt files."""

from __future__ import annotations

import argparse
import re
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_DIR = PROJECT_ROOT / "source_receipts" / "emls"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "intermediate_files" / "htmls_from_emls"


def safe_stem(path: Path) -> str:
    """Return a filesystem-friendly stem while preserving useful invoice text."""
    stem = path.stem.strip()
    stem = re.sub(r"[^\w.\-()!# ]+", "_", stem)
    stem = re.sub(r"\s+", " ", stem)
    return stem or "message"


def decode_payload(part: Message) -> str:
    payload = part.get_payload(decode=True)
    charset = part.get_content_charset() or "utf-8"

    if payload is None:
        raw_payload = part.get_payload()
        return raw_payload if isinstance(raw_payload, str) else ""

    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def find_html_body(message: EmailMessage) -> str | None:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_maintype() == "multipart":
                continue
            if part.get_content_type() == "text/html":
                return decode_payload(part)
        return None

    if message.get_content_type() == "text/html":
        return decode_payload(message)
    return None


def convert_eml_file(eml_path: Path, output_dir: Path) -> Path | None:
    with eml_path.open("rb") as handle:
        message = BytesParser(policy=policy.default).parse(handle)

    html_body = find_html_body(message)
    if html_body is None:
        return None

    output_path = output_dir / f"{safe_stem(eml_path)}.html"
    output_path.write_text(html_body, encoding="utf-8")
    return output_path


def convert_all(input_dir: Path, output_dir: Path) -> tuple[list[Path], list[Path]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    converted: list[Path] = []
    skipped: list[Path] = []

    for eml_path in sorted(input_dir.glob("*.eml")):
        output_path = convert_eml_file(eml_path, output_dir)
        if output_path is None:
            skipped.append(eml_path)
        else:
            converted.append(output_path)

    return converted, skipped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract the HTML body from every .eml file in a directory."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"Directory containing .eml files. Default: {DEFAULT_INPUT_DIR}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for extracted .html files. Default: {DEFAULT_OUTPUT_DIR}",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()

    if not input_dir.is_dir():
        raise SystemExit(f"Input directory does not exist: {input_dir}")

    converted, skipped = convert_all(input_dir, output_dir)

    print(f"Converted {len(converted)} .eml file(s) to {output_dir}")
    if skipped:
        print(f"Skipped {len(skipped)} file(s) without an HTML body:")
        for path in skipped:
            print(f"  - {path}")

    return 0 if converted or not skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
