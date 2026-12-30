"""Focused offline tests for bundled logo decoding and renderer fallback paths."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
LOGO_PATH = ROOT / "assets" / "logo.png"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import render_pdf  # noqa: E402


class RecordingCanvas:
    """Minimal canvas double that records drawing calls and forces image decoding."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.images: list[dict[str, Any]] = []
        self.round_rects: list[tuple[float, float, float, float, float, int, int]] = []
        self.centred_strings: list[tuple[float, float, str]] = []
        self.fill_colors: list[Any] = []
        self.fonts: list[tuple[str, float]] = []
        self.save_count = 0
        self.restore_count = 0
        self.state_depth = 0
        self.min_state_depth = 0

    def saveState(self) -> None:
        self.save_count += 1
        self.state_depth += 1
        self.calls.append(("saveState",))

    def restoreState(self) -> None:
        self.restore_count += 1
        self.state_depth -= 1
        self.min_state_depth = min(self.min_state_depth, self.state_depth)
        self.calls.append(("restoreState",))

    def setFillColor(self, color: Any) -> None:
        self.fill_colors.append(color)
        self.calls.append(("setFillColor", color))

    def setFont(self, name: str, size: float) -> None:
        self.fonts.append((name, size))
        self.calls.append(("setFont", name, size))

    def roundRect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        radius: float,
        stroke: int = 1,
        fill: int = 0,
    ) -> None:
        self.round_rects.append((x, y, width, height, radius, stroke, fill))
        self.calls.append(("roundRect", x, y, width, height, radius, stroke, fill))

    def drawCentredString(self, x: float, y: float, text: str) -> None:
        self.centred_strings.append((x, y, text))
        self.calls.append(("drawCentredString", x, y, text))

    def drawImage(
        self,
        image: Any,
        x: float,
        y: float,
        width: float | None = None,
        height: float | None = None,
        mask: Any = None,
        preserveAspectRatio: bool = False,
        **kwargs: Any,
    ) -> None:
        reader = image if isinstance(image, ImageReader) else ImageReader(str(image))
        iw, ih = reader.getSize()
        rgb_data = reader.getRGBData()
        record = {
            "image": reader,
            "x": x,
            "y": y,
            "width": width,
            "height": height,
            "mask": mask,
            "preserveAspectRatio": preserveAspectRatio,
            "decoded_size": (iw, ih),
            "rgb_bytes": len(rgb_data),
        }
        self.images.append(record)
        self.calls.append(("drawImage", record))


class RendererLogoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pal = render_pdf.palette()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp_dir = Path(temp.name)

    def _assert_fallback_drawn(
        self,
        canvas: RecordingCanvas,
        expected_x: float,
        expected_y: float,
        expected_size: float,
        expected_rect_fill: Any,
        expected_text_fill: Any,
    ) -> None:
        self.assertEqual(canvas.images, [])
        self.assertEqual(len(canvas.round_rects), 1)
        x, y, w, h, radius, stroke, fill = canvas.round_rects[0]
        self.assertAlmostEqual(x, expected_x)
        self.assertAlmostEqual(y, expected_y)
        self.assertAlmostEqual(w, expected_size)
        self.assertAlmostEqual(h, expected_size)
        self.assertAlmostEqual(radius, expected_size * 0.18)
        self.assertEqual(stroke, 0)
        self.assertEqual(fill, 1)

        self.assertEqual(len(canvas.centred_strings), 1)
        tx, ty, text = canvas.centred_strings[0]
        self.assertAlmostEqual(tx, expected_x + expected_size / 2.0)
        self.assertAlmostEqual(ty, expected_y + expected_size / 2.0 - expected_size * 0.18)
        self.assertEqual(text, "CT")

        self.assertEqual(canvas.fill_colors, [expected_rect_fill, expected_text_fill])
        self.assertEqual(canvas.fonts, [("Helvetica-Bold", expected_size * 0.5)])
        self.assertGreaterEqual(canvas.save_count, 1)
        self.assertEqual(canvas.save_count, canvas.restore_count)
        self.assertEqual(canvas.state_depth, 0)
        self.assertEqual(canvas.min_state_depth, 0)

    def test_bundled_logo_decodes_with_positive_dimensions_and_pixels(self) -> None:
        self.assertTrue(LOGO_PATH.is_file(), f"Missing bundled logo: {LOGO_PATH}")
        reader = ImageReader(str(LOGO_PATH))
        iw, ih = reader.getSize()
        self.assertIsInstance(iw, int)
        self.assertIsInstance(ih, int)
        self.assertGreater(iw, 0)
        self.assertGreater(ih, 0)

        rgb_data = reader.getRGBData()
        self.assertIsInstance(rgb_data, (bytes, bytearray))
        self.assertGreater(len(rgb_data), 0)
        channels = {"L": 1, "RGB": 3, "CMYK": 4}.get(reader.mode)
        self.assertIsNotNone(channels, f"Unexpected decoded image mode: {reader.mode!r}")
        self.assertEqual(len(rgb_data), iw * ih * channels)
        self.assertGreater(len(set(rgb_data[: min(len(rgb_data), 4096)])), 1)

    def test_draw_logo_uses_bundled_image_without_fallback(self) -> None:
        size = 0.52 * inch
        canvas = RecordingCanvas()
        render_pdf.draw_logo(canvas, 12.0, 24.0, size, LOGO_PATH, self.pal)

        self.assertEqual(len(canvas.images), 1)
        self.assertEqual(canvas.round_rects, [])
        self.assertEqual(canvas.centred_strings, [])

        img = canvas.images[0]
        self.assertEqual(Path(img["image"].fileName).resolve(), LOGO_PATH.resolve())
        self.assertEqual(img["x"], 12.0)
        self.assertEqual(img["y"], 24.0)
        self.assertAlmostEqual(img["width"], size)
        self.assertAlmostEqual(img["height"], size)
        self.assertTrue(img["preserveAspectRatio"])
        self.assertEqual(img["mask"], "auto")
        iw, ih = img["decoded_size"]
        self.assertGreater(iw, 0)
        self.assertGreater(ih, 0)
        self.assertGreater(img["rgb_bytes"], 0)
        self.assertEqual(canvas.state_depth, 0)

    def test_logo_flowable_draws_bundled_image_proportionally(self) -> None:
        expected_reader = ImageReader(str(LOGO_PATH))
        iw, ih = expected_reader.getSize()
        expected_ratio = ih / iw

        size = 2.6 * inch
        expected_h = size * expected_ratio
        canvas = RecordingCanvas()
        flowable = render_pdf.LogoFlowable(LOGO_PATH, self.pal, size=size)
        flowable.canv = canvas
        wrapped_w, wrapped_h = flowable.wrap(400.0, 400.0)
        self.assertAlmostEqual(wrapped_w, size)
        self.assertAlmostEqual(wrapped_h, size * 0.52)

        flowable.draw()

        self.assertEqual(len(canvas.images), 1)
        self.assertEqual(canvas.round_rects, [])
        self.assertEqual(canvas.centred_strings, [])

        img = canvas.images[0]
        self.assertEqual(Path(img["image"].fileName).resolve(), LOGO_PATH.resolve())
        self.assertEqual(img["x"], 0)
        self.assertEqual(img["y"], 0)
        self.assertAlmostEqual(img["width"], size)
        self.assertAlmostEqual(img["height"], expected_h)
        self.assertAlmostEqual(img["height"] / img["width"], expected_ratio)
        self.assertAlmostEqual(flowable.height, expected_h)
        self.assertTrue(img["preserveAspectRatio"])
        self.assertEqual(img["mask"], "auto")
        self.assertEqual(img["decoded_size"], (iw, ih))
        self.assertGreater(img["rgb_bytes"], 0)
        self.assertEqual(canvas.state_depth, 0)

    def test_draw_logo_fallback_cases_restore_canvas_state(self) -> None:
        unreadable = self.tmp_dir / "unreadable.png"
        unreadable.write_bytes(b"not a valid png image")
        missing = self.tmp_dir / "missing-logo.png"

        size = 0.40 * inch
        cases = (
            ("no_logo", None, False),
            ("no_logo_on_dark", None, True),
            ("missing_path", missing, False),
            ("unreadable_image", unreadable, False),
        )
        for label, path, on_dark in cases:
            with self.subTest(case=label):
                canvas = RecordingCanvas()
                render_pdf.draw_logo(canvas, 8.0, 16.0, size, path, self.pal, on_dark=on_dark)
                rect_fill = self.pal["white"] if on_dark else self.pal["accent"]
                text_fill = self.pal["accent"] if on_dark else self.pal["white"]
                self._assert_fallback_drawn(canvas, 8.0, 16.0, size, rect_fill, text_fill)

    def test_logo_flowable_fallback_cases_restore_canvas_state(self) -> None:
        unreadable = self.tmp_dir / "unreadable.png"
        unreadable.write_bytes(b"not a valid png image")
        missing = self.tmp_dir / "missing-logo.png"

        size = 2.6 * inch
        fallback_size = size * 0.4
        cases = (
            ("no_logo", None),
            ("missing_path", missing),
            ("unreadable_image", unreadable),
        )
        for label, path in cases:
            with self.subTest(case=label):
                canvas = RecordingCanvas()
                flowable = render_pdf.LogoFlowable(path, self.pal, size=size)
                flowable.canv = canvas
                flowable.draw()
                self._assert_fallback_drawn(
                    canvas,
                    0.0,
                    0.0,
                    fallback_size,
                    self.pal["accent"],
                    self.pal["white"],
                )


if __name__ == "__main__":
    unittest.main()
