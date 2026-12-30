"""Tests for the local Markdown-to-PDF renderer (scripts/render_pdf.py).

Uses only synthetic Markdown and temporary output paths. Standard-library
discovery succeeds even when optional rendering or preview libraries are
absent; tests skip explicitly when their dependencies are unavailable.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RENDER_SCRIPT = REPO_ROOT / "scripts" / "render_pdf.py"
BUNDLED_LOGO = REPO_ROOT / "assets" / "logo.png"

HAS_REPORTLAB = importlib.util.find_spec("reportlab") is not None
HAS_PREVIEW = (
    importlib.util.find_spec("pypdfium2") is not None
    and importlib.util.find_spec("PIL") is not None
)

SYNTHETIC_MARKDOWN = """\
# Synthetic Artifact Title

## 1. Summary Section

Opening paragraph with **bold text**, __alternate bold__, A & B <tag>,
and a hard break line.<br/>Second line after break.

### Bullet Overview

- First bullet with **emphasis**
- Second bullet with <angle> & ampersand

## Details Table

| Field | Value |
| --- | ---: |
| Status | Ready |
| Scope | Local & Offline |

> Important synthetic callout
> spanning two lines.

[PAGE_BREAK]

## 2. Second Page

Closing paragraph on the next page.
"""


def _load_renderer():
    spec = importlib.util.spec_from_file_location("render_pdf", RENDER_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_cli(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RENDER_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _extract_pdf_text(pdf_path: Path) -> list[str]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        texts: list[str] = []
        for idx in range(len(doc)):
            page = doc[idx]
            textpage = page.get_textpage()
            try:
                texts.append(textpage.get_text_range())
            finally:
                textpage.close()
                page.close()
        return texts
    finally:
        doc.close()


def _expected_montage_grid(page_count: int, page_size: tuple[int, int], cols: int | None = None,
                           gutter: int = 26, border: int = 1) -> tuple[int, int, int, int]:
    if cols is None:
        cols = 1 if page_count == 1 else (2 if page_count <= 4 else 3)
    rows = (page_count + cols - 1) // cols
    pw, ph = page_size
    cell_w = pw + 2 * border
    cell_h = ph + 2 * border
    width = gutter + cols * (cell_w + gutter)
    height = gutter + rows * (cell_h + gutter)
    return cols, rows, width, height


@unittest.skipUnless(HAS_REPORTLAB, "reportlab is not installed")
class PdfStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.renderer = _load_renderer()
        from reportlab.lib.pagesizes import LETTER
        from reportlab.lib.units import inch

        cls.pal = cls.renderer.palette()
        cls.styles = cls.renderer.make_styles(cls.pal)
        cls.available = LETTER[0] - 2 * 0.72 * inch

    def test_inline_markup_escaping_and_bold(self) -> None:
        rendered = self.renderer.inline_markup(
            "A & B <raw> **strong** __alt__ line1<br/>line2"
        )
        self.assertIn("A &amp; B &lt;raw&gt;", rendered)
        self.assertIn("<b>strong</b>", rendered)
        self.assertIn("<b>alt</b>", rendered)
        self.assertIn("line1<br/>line2", rendered)
        self.assertNotIn("<raw>", rendered)

    def test_table_separator_detection(self) -> None:
        self.assertTrue(self.renderer.is_table_sep(["---", ":---:", "---:"]))
        self.assertFalse(self.renderer.is_table_sep(["Field", "Value"]))
        self.assertFalse(self.renderer.is_table_sep(["--", "---"]))

        rows = self.renderer.parse_table_rows(
            [
                "| Field | Value |",
                "| --- | ---: |",
                "| Status | Ready |",
            ]
        )
        self.assertEqual(rows, [["Field", "Value"], ["Status", "Ready"]])

    def test_markdown_to_story_elements(self) -> None:
        from reportlab.platypus import ListFlowable, PageBreak, Paragraph, Spacer, Table

        story = self.renderer.markdown_to_story(
            SYNTHETIC_MARKDOWN, self.styles, self.available, self.pal
        )

        self.assertTrue(any(isinstance(f, Spacer) for f in story))
        page_breaks = [f for f in story if isinstance(f, PageBreak)]
        self.assertEqual(len(page_breaks), 1)

        paragraphs = [f for f in story if isinstance(f, Paragraph)]
        style_names = [p.style.name for p in paragraphs]
        self.assertIn("Title", style_names)
        self.assertIn("Heading2", style_names)
        self.assertIn("Heading3", style_names)
        self.assertIn("Body", style_names)

        title_text = next(p.text for p in paragraphs if p.style.name == "Title")
        self.assertEqual(title_text, "Synthetic Artifact Title")

        h2_texts = [p.text for p in paragraphs if p.style.name == "Heading2"]
        self.assertTrue(any("01" in t and "Summary Section" in t for t in h2_texts))
        self.assertTrue(any(t == "Details Table" for t in h2_texts))
        self.assertTrue(any("02" in t and "Second Page" in t for t in h2_texts))

        h3_text = next(p.text for p in paragraphs if p.style.name == "Heading3")
        self.assertEqual(h3_text, "Bullet Overview")

        body_texts = [p.text for p in paragraphs if p.style.name == "Body"]
        opening = body_texts[0]
        self.assertIn("<b>bold text</b>", opening)
        self.assertIn("<b>alternate bold</b>", opening)
        self.assertIn("A &amp; B &lt;tag&gt;", opening)
        self.assertIn("<br/>Second line after break.", opening)
        self.assertIn("Closing paragraph on the next page.", body_texts[-1])

        lists = [f for f in story if isinstance(f, ListFlowable)]
        self.assertEqual(len(lists), 1)
        list_items = list(lists[0]._flowables)
        self.assertEqual(len(list_items), 2)
        first_item_text = list_items[0]._flowables[0].text
        second_item_text = list_items[1]._flowables[0].text
        self.assertIn("<b>emphasis</b>", first_item_text)
        self.assertIn("&lt;angle&gt; &amp; ampersand", second_item_text)

        tables = [f for f in story if isinstance(f, Table)]
        self.assertEqual(len(tables), 2)

        data_table, callout_table = tables
        self.assertEqual(len(data_table._cellvalues), 3)  # header + 2 data rows; separator skipped
        self.assertEqual(data_table._cellvalues[0][0].text, "Field")
        self.assertEqual(data_table._cellvalues[1][0].text, "Status")
        self.assertEqual(data_table._cellvalues[2][1].text, "Local &amp; Offline")

        callout_para = callout_table._cellvalues[0][0]
        self.assertEqual(callout_para.style.name, "CalloutBody")
        self.assertEqual(callout_para.text, "Important synthetic callout spanning two lines.")


@unittest.skipUnless(HAS_REPORTLAB, "reportlab is not installed")
class PdfCliTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.md_path = self.tmp / "sample.md"
        self.md_path.write_text(SYNTHETIC_MARKDOWN, encoding="utf-8")

    def _base_args(self, out_pdf: Path) -> list[str]:
        return [
            "--markdown", str(self.md_path),
            "--out", str(out_pdf),
            "--title", "Synthetic Report",
            "--eyebrow", "Example Org",
            "--doc-type", "TEST REPORT",
            "--subtitle", "Generated locally for verification",
            "--meta", "DOC ID=TEST-001",
            "--meta", "DATE=2026-01-01",
            "--meta", "PREPARED BY=Local Suite",
            "--watermark", "SYNTHETIC",
            "--footer", "Local test artifact",
        ]

    def _assert_readable_pdf_header(self, pdf_path: Path) -> None:
        self.assertTrue(pdf_path.exists(), f"expected PDF at {pdf_path}")
        raw = pdf_path.read_bytes()
        self.assertTrue(raw.startswith(b"%PDF-"), "output does not start with %PDF- header")
        self.assertGreater(len(raw), 500)

    def test_cli_with_cover_and_missing_logo(self) -> None:
        out_pdf = self.tmp / "with_cover_missing_logo.pdf"
        missing_logo = self.tmp / "does_not_exist.png"
        args = self._base_args(out_pdf) + ["--logo", str(missing_logo)]
        proc = _run_cli(args)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self._assert_readable_pdf_header(out_pdf)

        if HAS_PREVIEW:
            texts = _extract_pdf_text(out_pdf)
            self.assertEqual(len(texts), 3)
            self.assertIn("Synthetic Report", texts[0])
            self.assertIn("Synthetic Artifact Title", texts[1])
            self.assertIn("Second Page", texts[2])

    def test_cli_without_cover_and_missing_logo(self) -> None:
        out_pdf = self.tmp / "no_cover_missing_logo.pdf"
        missing_logo = self.tmp / "missing_logo.png"
        args = self._base_args(out_pdf) + ["--no-cover", "--logo", str(missing_logo)]
        proc = _run_cli(args)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self._assert_readable_pdf_header(out_pdf)

        if HAS_PREVIEW:
            texts = _extract_pdf_text(out_pdf)
            self.assertEqual(len(texts), 2)
            self.assertIn("Synthetic Artifact Title", texts[0])
            self.assertIn("Second Page", texts[1])

    def test_cli_with_bundled_logo_decodes_locally(self) -> None:
        if not BUNDLED_LOGO.exists():
            self.skipTest("bundled assets/logo.png is absent in text-only installation")

        from reportlab.lib.utils import ImageReader

        iw, ih = ImageReader(str(BUNDLED_LOGO)).getSize()
        self.assertGreater(iw, 0)
        self.assertGreater(ih, 0)

        out_pdf = self.tmp / "with_bundled_logo.pdf"
        args = self._base_args(out_pdf) + ["--logo", str(BUNDLED_LOGO)]
        proc = _run_cli(args)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self._assert_readable_pdf_header(out_pdf)

        if HAS_PREVIEW:
            from PIL import Image

            with Image.open(BUNDLED_LOGO) as logo_img:
                logo_img.load()
                self.assertEqual(logo_img.size, (iw, ih))

    @unittest.skipUnless(HAS_PREVIEW, "pypdfium2 and pillow are required for PNG montage tests")
    def test_cli_png_montage_grid(self) -> None:
        import pypdfium2 as pdfium
        from PIL import Image

        scale = 0.5
        out_pdf = self.tmp / "montage_source.pdf"
        out_png = self.tmp / "montage.png"
        args = self._base_args(out_pdf) + ["--png", str(out_png), "--scale", str(scale)]
        if BUNDLED_LOGO.exists():
            args.extend(["--logo", str(BUNDLED_LOGO)])
        proc = _run_cli(args)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self._assert_readable_pdf_header(out_pdf)
        self.assertTrue(out_png.exists())

        doc = pdfium.PdfDocument(str(out_pdf))
        try:
            page_count = len(doc)
            self.assertEqual(page_count, 3)
            rendered_size = doc[0].render(scale=scale).to_pil().size
        finally:
            doc.close()

        cols, rows, expected_w, expected_h = _expected_montage_grid(page_count, rendered_size)
        self.assertEqual((cols, rows), (2, 2))
        with Image.open(out_png) as montage_img:
            montage_img.load()
            self.assertEqual(montage_img.size, (expected_w, expected_h))
            self.assertGreaterEqual(montage_img.width, cols * rendered_size[0])
            self.assertGreaterEqual(montage_img.height, rows * rendered_size[1])


if __name__ == "__main__":
    unittest.main()
