"""Tests for email catalog consistency and template extraction."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render_email.py"
CATALOG_MD = ROOT / "references" / "email-catalog.md"
INDEX_JSON = ROOT / "references" / "template-index.json"


def load_render_email():
    spec = importlib.util.spec_from_file_location("render_email", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["render_email"] = module
    spec.loader.exec_module(module)
    return module


def load_index() -> list[dict[str, str]]:
    data = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    return data["templates"]


def parse_catalog_sections(text: str) -> list[tuple[str, str]]:
    """Return (template_id, body) pairs from email-catalog.md in order."""
    sections: list[tuple[str, str]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("### "):
            template_id = line[4:].strip()
            body_lines: list[str] = []
            i += 1
            while i < len(lines) and not re.match(r"^#{2,3} ", lines[i]):
                body_lines.append(lines[i])
                i += 1
            sections.append((template_id, "\n".join(body_lines).strip()))
            continue
        i += 1
    return sections


class TestEmailCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.render_email = load_render_email()
        cls.templates = load_index()
        cls.catalog_text = CATALOG_MD.read_text(encoding="utf-8")
        cls.catalog_sections = parse_catalog_sections(cls.catalog_text)
        cls.catalog_map = dict(cls.catalog_sections)

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_index_matches_catalog_headings(self) -> None:
        indexed_ids = [item["id"] for item in self.templates]
        catalog_ids = [tid for tid, _ in self.catalog_sections]

        self.assertEqual(len(indexed_ids), 52)
        self.assertEqual(len(set(indexed_ids)), 52)
        self.assertEqual(len(catalog_ids), 52)
        self.assertEqual(len(set(catalog_ids)), 52)
        self.assertEqual(indexed_ids, catalog_ids)

    def test_extract_every_template_has_no_leaks(self) -> None:
        heading_re = re.compile(r"^#{1,3} ", re.MULTILINE)
        for item in self.templates:
            tid = item["id"]
            with self.subTest(template_id=tid):
                body = self.render_email.extract_template(tid)
                expected = self.catalog_map[tid]
                self.assertTrue(body)
                self.assertEqual(body, expected)
                self.assertTrue(body.startswith("Subject: "))
                self.assertEqual(len(re.findall(r"^Subject: ", body, re.MULTILINE)), 1)
                self.assertIsNone(heading_re.search(body), f"Heading leaked into {tid}")

    def test_stage_transition_boundary(self) -> None:
        body = self.render_email.extract_template("cold-founders")
        self.assertNotIn("## Follow-Up Emails", body)
        self.assertNotIn("followup-workflow-map", body)
        self.assertNotIn("Re: Agentic workflow idea", body)
        self.assertTrue(body.endswith("Is there one workflow at {company} worth mapping?"))

        result = self.run_cli("--template", "cold-founders", "--no-pdf")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), body)
        self.assertNotIn("## Follow-Up Emails", result.stdout)

    def test_adjacent_templates_within_stage(self) -> None:
        first = self.render_email.extract_template("cold-problem-pilot")
        second = self.render_email.extract_template("cold-operations-bottleneck")
        penultimate = self.render_email.extract_template("cold-ops-knowledge")
        last_in_stage = self.render_email.extract_template("cold-founders")

        self.assertNotIn("cold-operations-bottleneck", first)
        self.assertNotIn("Reducing manual triage around", first)
        self.assertNotIn("cold-technical-evaluation", second)
        self.assertNotIn("Evaluation-first agentic workflow", second)
        self.assertNotIn("cold-founders", penultimate)
        self.assertNotIn("A scoped AI workflow pilot", penultimate)
        self.assertNotIn("cold-ops-knowledge", last_in_stage)

    def test_last_template_extracts_to_eof(self) -> None:
        body = self.render_email.extract_template("reengage-old-opportunity")
        self.assertTrue(body.startswith("Subject: Rechecking {workflow}"))
        self.assertTrue(body.endswith("Should we revisit it?"))
        self.assertNotIn("## ", body)
        self.assertNotIn("### ", body)

    def test_list_columns_and_stage_filtering(self) -> None:
        full = self.run_cli("--list")
        self.assertEqual(full.returncode, 0)
        lines = [line for line in full.stdout.splitlines() if line]
        expected_lines = [
            f"{item['id']}\t{item['stage']}\t{item['subject']}"
            for item in self.templates
        ]
        self.assertEqual(lines, expected_lines)
        for line in lines:
            self.assertEqual(len(line.split("\t")), 3)

        for stage in ("cold_outreach", "follow_up", "reengagement"):
            with self.subTest(stage=stage):
                filtered = self.run_cli("--list", "--stage", stage)
                self.assertEqual(filtered.returncode, 0)
                expected_stage = [
                    f"{item['id']}\t{item['stage']}\t{item['subject']}"
                    for item in self.templates
                    if item["stage"] == stage
                ]
                self.assertEqual(filtered.stdout.splitlines(), expected_stage)

        missing = self.run_cli("--list", "--stage", "nonexistent_stage")
        self.assertEqual(missing.returncode, 0)
        self.assertEqual(missing.stdout, "")

    def test_unknown_template_id(self) -> None:
        with self.assertRaises(KeyError):
            self.render_email.extract_template("does-not-exist")

        result = self.run_cli("--template", "does-not-exist", "--no-pdf")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Unknown template: does-not-exist", result.stderr)

    def test_markdown_only_with_vars_equals_and_omitted_placeholder(self) -> None:
        default_pdf = ROOT / "output" / "cold-problem-pilot.pdf"
        with tempfile.TemporaryDirectory() as tmpdir:
            out_pdf = Path(tmpdir) / "draft.pdf"
            result = self.run_cli(
                "--template",
                "cold-problem-pilot",
                "--no-pdf",
                "--out",
                str(out_pdf),
                "--var",
                "company=Acme",
                "--var",
                "workflow=triage=v2",
                "--var",
                "trigger=queue=high",
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("Subject: Agentic workflow idea for Acme", result.stdout)
            self.assertIn("triage=v2", result.stdout)
            self.assertIn("queue=high", result.stdout)
            self.assertIn("{prospect_name}", result.stdout)
            self.assertNotIn("{company}", result.stdout)
            self.assertNotIn("{workflow}", result.stdout)
            self.assertNotIn("{trigger}", result.stdout)
            self.assertFalse(out_pdf.exists())
            self.assertFalse(default_pdf.exists())


if __name__ == "__main__":
    unittest.main()
