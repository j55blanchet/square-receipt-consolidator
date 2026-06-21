# Receipt Consolidator

Utilities for consolidating receipts that arrive in multiple source formats into a chosen output format.

Current supported workflow:

- Source `.eml` email invoice receipts are extracted to HTML.
- Extracted HTML receipts are optionally renamed by paid date.
- Extracted HTML receipts are rendered to `.png` with Chrome.
- Source `.png` receipts, such as screenshots from text messages, are copied directly.
- Converted PNGs and source PNGs are collected into `output/pngs_all`.

The scripts are intentionally small and dependency-light. Rendering HTML to PNG requires Chrome or Chromium.

## Directory Layout

```text
source_receipts/
  emls/                  # Put source .eml receipt files here.
  pngs/                  # Put source .png receipt files here.
intermediate_files/
  htmls_from_emls/       # Generated HTML extracted from .eml files.
  png_from_emls/         # Generated PNGs rendered from extracted HTML.
output/
  pngs_all/              # Final consolidated PNG receipts.
scripts/
```

The source receipt directories and final output directory have tracked `.gitkeep` placeholders, while receipt files and generated intermediates are ignored by Git.

## Full PNG Workflow

```bash
python3 scripts/consolidate_receipts.py
```

This creates or refreshes email-derived PNGs and then collects all PNG receipts into:

```text
output/pngs_all
```

If a source PNG has the same filename as a converted PNG, the copy step keeps both by adding a source label to the later copy, for example `2026-02-24-source.png`.

## Copy Existing PNG Outputs Only

After running converters, collect converted PNGs and source PNGs without rerendering:

```bash
python3 scripts/copy_all_outputs.py
```

## Individual Steps

Extract HTML from EML files:

```bash
python3 scripts/convert_eml.py
```

Rename extracted invoice HTML files by paid date:

```bash
python3 scripts/rename_converted_html.py
```

Render extracted HTML files to PNG:

```bash
python3 scripts/render_html_to_png.py
```

## Useful Options

Use a specific Chrome or Chromium executable:

```bash
python3 scripts/render_html_to_png.py --chrome-path "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

Override the default Chrome screenshot width:

```bash
python3 scripts/render_html_to_png.py --width 1200
```

Overwrite same-named files in the final PNG output directory:

```bash
python3 scripts/copy_all_outputs.py --overwrite
```
