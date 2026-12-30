"""Unit tests for the handoff from email drafting to local artifact creation."""

from __future__ import annotations

import builtins
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("render_email", REPO_ROOT / "scripts" / "render_email.py")
assert SPEC and SPEC.loader
render_email = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render_email)

_MISSING = object()
TEMPLATE_ID = "demo-handoff"
TEMPLATE_BODY = "Subject: Idea for {company}\n\nHi {recipient},\n\nDraft around {workflow}.\n"


def make_fake_render_pdf(
    calls: list[tuple[str, tuple[object, ...]]],
    *,
    fail_build: Exception | None = None,
) -> types.ModuleType:
    """Create a recording substitute for scripts/render_pdf.py."""
    module = types.ModuleType("render_pdf")

    def build_pdf(text: str, cfg: dict[str, object], out_path: Path) -> None:
        calls.append(("build_pdf", (text, dict(cfg), out_path)))
        if fail_build is not None:
            raise fail_build

    def montage(pdf_path: Path, png_path: Path) -> None:
        calls.append(("montage", (pdf_path, png_path)))

    module.build_pdf = build_pdf  # type: ignore[attr-defined]
    module.montage = montage  # type: ignore[attr-defined]
    return module


class EmailArtifactsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_sys_path = list(sys.path)
        self._orig_render_pdf = sys.modules.get("render_pdf", _MISSING)
        self.addCleanup(self._restore_import_state)

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp_root = Path(temp.name) / "skill-root"
        (self.tmp_root / "references").mkdir(parents=True)
        (self.tmp_root / "assets").mkdir(parents=True)

        self.index_path = self.tmp_root / "references" / "template-index.json"
        self.index_path.write_text(
            json.dumps(
                {
                    "templates": [
                        {
                            "id": TEMPLATE_ID,
                            "stage": "cold_outreach",
                            "subject": "Default subject for {company}",
                            "cta": "review",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.catalog_path = self.tmp_root / "references" / "email-catalog.md"
        self.catalog_path.write_text(
            f"# Catalog\n\n### {TEMPLATE_ID}\n{TEMPLATE_BODY}\n### other-template\nUnused.\n",
            encoding="utf-8",
        )
        self.default_logo = self.tmp_root / "assets" / "logo.png"
        self.default_logo.write_bytes(b"synthetic-logo")

        self.enterContext(mock.patch.object(render_email, "ROOT", self.tmp_root))
        self.enterContext(mock.patch.object(render_email, "INDEX_JSON", self.index_path))
        self.enterContext(mock.patch.object(render_email, "CATALOG_MD", self.catalog_path))

    def _restore_import_state(self) -> None:
        sys.path[:] = self._orig_sys_path
        if self._orig_render_pdf is _MISSING:
            sys.modules.pop("render_pdf", None)
        else:
            sys.modules["render_pdf"] = self._orig_render_pdf  # type: ignore[assignment]

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["render_email.py", *argv]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = render_email.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_default_output_location_and_defaults(self) -> None:
        calls: list[tuple[str, tuple[object, ...]]] = []
        sys.modules["render_pdf"] = make_fake_render_pdf(calls)

        code, stdout, stderr = self._run_main(
            [
                "--template",
                TEMPLATE_ID,
                "--var",
                "company=Acme",
                "--var",
                "recipient=Alex",
                "--var",
                "workflow=triage",
            ]
        )

        expected_text = "Subject: Idea for Acme\n\nHi Alex,\n\nDraft around triage."
        expected_pdf = self.tmp_root / "output" / f"{TEMPLATE_ID}.pdf"
        self.assertEqual(code, 0)
        self.assertEqual(stdout.strip(), expected_text)
        self.assertIn(f"PDF: {expected_pdf}", stderr)
        self.assertTrue(expected_pdf.parent.is_dir())

        self.assertEqual([name for name, _ in calls], ["build_pdf"])
        built_text, cfg, built_path = calls[0][1]
        self.assertEqual(built_text, expected_text)
        self.assertEqual(built_path, expected_pdf)
        self.assertEqual(cfg["title"], "Default subject for {company}")
        self.assertEqual(cfg["doc_type"], "COLD OUTREACH")
        self.assertEqual(cfg["subtitle"], "")
        self.assertEqual(cfg["logo"], self.default_logo)
        self.assertTrue(cfg["cover"])
        self.assertEqual(cfg["meta"][0], ("REFERENCE", TEMPLATE_ID.upper()))
        self.assertEqual(cfg["doc_id"], TEMPLATE_ID.upper())

    def test_explicit_nested_destinations_and_forwarded_options(self) -> None:
        calls: list[tuple[str, tuple[object, ...]]] = []
        sys.modules["render_pdf"] = make_fake_render_pdf(calls)

        custom_logo = self.tmp_root / "branding" / "custom-logo.png"
        custom_logo.parent.mkdir(parents=True)
        custom_logo.write_bytes(b"custom-logo")

        out_pdf = self.tmp_root / "nested" / "pdf" / "handoff.pdf"
        md_out = self.tmp_root / "nested" / "markdown" / "handoff.md"
        png_out = self.tmp_root / "nested" / "preview" / "handoff.png"

        code, stdout, stderr = self._run_main(
            [
                "--template",
                TEMPLATE_ID,
                "--var",
                "company=Northwind",
                "--var",
                "recipient=Jordan",
                "--var",
                "workflow=intake",
                "--out",
                str(out_pdf),
                "--markdown-out",
                str(md_out),
                "--png",
                str(png_out),
                "--title",
                "Pilot Draft",
                "--subtitle",
                "Prepared for <b>Northwind</b>",
                "--doc-type",
                "OUTREACH NOTE",
                "--meta",
                "REF=NW-42",
                "--meta",
                "OWNER=Sales Ops",
                "--logo",
                str(custom_logo),
                "--no-cover",
            ]
        )

        self.assertEqual(code, 0)
        self.assertIn(f"PDF: {out_pdf}", stderr)
        self.assertTrue(out_pdf.parent.is_dir())
        self.assertTrue(md_out.is_file())

        written_md = md_out.read_text(encoding="utf-8")
        self.assertEqual(written_md, stdout.rstrip("\n"))

        self.assertEqual([name for name, _ in calls], ["build_pdf", "montage"])
        built_text, cfg, built_path = calls[0][1]
        self.assertEqual(written_md, built_text)
        self.assertEqual(built_path, out_pdf)
        self.assertEqual(cfg["title"], "Pilot Draft")
        self.assertEqual(cfg["subtitle"], "Prepared for <b>Northwind</b>")
        self.assertEqual(cfg["doc_type"], "OUTREACH NOTE")
        self.assertEqual(cfg["meta"], [("REF", "NW-42"), ("OWNER", "Sales Ops")])
        self.assertEqual(cfg["doc_id"], "NW-42")
        self.assertEqual(cfg["logo"], custom_logo)
        self.assertFalse(cfg["cover"])

        montage_pdf, montage_png = calls[1][1]
        self.assertEqual(montage_pdf, out_pdf)
        self.assertEqual(montage_png, png_out)

    def test_missing_logo_passes_none(self) -> None:
        calls: list[tuple[str, tuple[object, ...]]] = []
        sys.modules["render_pdf"] = make_fake_render_pdf(calls)
        missing_logo = self.tmp_root / "branding" / "absent.png"

        code, _, _ = self._run_main(["--template", TEMPLATE_ID, "--logo", str(missing_logo)])

        self.assertEqual(code, 0)
        self.assertEqual([name for name, _ in calls], ["build_pdf"])
        cfg = calls[0][1][1]
        self.assertIsNone(cfg["logo"])

    def test_png_not_requested_when_build_pdf_fails(self) -> None:
        calls: list[tuple[str, tuple[object, ...]]] = []
        sys.modules["render_pdf"] = make_fake_render_pdf(calls, fail_build=RuntimeError("synthetic build failure"))

        out_pdf = self.tmp_root / "out" / "failed.pdf"
        png_out = self.tmp_root / "out" / "failed.png"

        with self.assertRaisesRegex(RuntimeError, "synthetic build failure"):
            self._run_main(
                [
                    "--template",
                    TEMPLATE_ID,
                    "--out",
                    str(out_pdf),
                    "--png",
                    str(png_out),
                ]
            )

        self.assertEqual([name for name, _ in calls], ["build_pdf"])

    def test_no_pdf_prints_draft_without_loading_engine_or_preview(self) -> None:
        sys.modules.pop("render_pdf", None)
        real_import = builtins.__import__
        import_attempts: list[str] = []

        def guarded_import(name: str, globals_=None, locals_=None, fromlist=(), level: int = 0):
            if name == "render_pdf":
                import_attempts.append(name)
                raise AssertionError("render_pdf must not be imported when --no-pdf is set")
            return real_import(name, globals_, locals_, fromlist, level)

        with mock.patch.object(builtins, "__import__", side_effect=guarded_import):
            code, stdout, stderr = self._run_main(
                [
                    "--template",
                    TEMPLATE_ID,
                    "--var",
                    "company=Contoso",
                    "--var",
                    "recipient=Taylor",
                    "--var",
                    "workflow=approvals",
                    "--png",
                    str(self.tmp_root / "preview.png"),
                    "--no-pdf",
                ]
            )

        self.assertEqual(code, 0)
        self.assertEqual(import_attempts, [])
        self.assertNotIn("render_pdf", sys.modules)
        self.assertEqual(stdout.strip(), "Subject: Idea for Contoso\n\nHi Taylor,\n\nDraft around approvals.")
        self.assertEqual(stderr, "")
        self.assertFalse((self.tmp_root / "output").exists())
        self.assertFalse((self.tmp_root / "preview.png").exists())

    def test_unknown_template_returns_error_without_loading_engine(self) -> None:
        sys.modules.pop("render_pdf", None)
        code, stdout, stderr = self._run_main(["--template", "does-not-exist"])

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("Unknown template: does-not-exist", stderr)
        self.assertNotIn("render_pdf", sys.modules)

    def test_import_error_skips_pdf_gracefully(self) -> None:
        sys.modules.pop("render_pdf", None)
        real_import = builtins.__import__

        def missing_render_pdf(name: str, globals_=None, locals_=None, fromlist=(), level: int = 0):
            if name == "render_pdf":
                raise ImportError("synthetic missing dependency")
            return real_import(name, globals_, locals_, fromlist, level)

        with mock.patch.object(builtins, "__import__", side_effect=missing_render_pdf):
            code, stdout, stderr = self._run_main(["--template", TEMPLATE_ID, "--var", "company=Example"])

        self.assertEqual(code, 0)
        self.assertIn("Subject: Idea for Example", stdout)
        self.assertIn("[skip PDF]", stderr)
        self.assertIn("synthetic missing dependency", stderr)


if __name__ == "__main__":
    unittest.main()
