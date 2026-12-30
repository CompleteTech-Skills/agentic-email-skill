"""Offline tests verifying template discovery, catalog parity, and doc references."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENDER_EMAIL = ROOT / "scripts" / "render_email.py"
INDEX_JSON = ROOT / "references" / "template-index.json"
CATALOG_MD = ROOT / "references" / "email-catalog.md"
BLUEPRINTS_MD = ROOT / "references" / "sequence-blueprints.md"
DECISION_TABLE_MD = ROOT / "references" / "use-case-decision-table.md"
SKILL_MD = ROOT / "SKILL.md"

BACKTICK_ID_RE = re.compile(r"`([a-z0-9]+-[a-z0-9-]+)`")
CATALOG_ENTRY_RE = re.compile(r"^### ([^\n]+)\nSubject: ([^\n]+)", re.MULTILINE)
CATALOG_HEADING_RE = re.compile(r"^### ([^\n]+)$", re.MULTILINE)


def run_list_cli(stage: str | None = None) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(RENDER_EMAIL), "--list"]
    if stage is not None:
        cmd.extend(["--stage", stage])
    with tempfile.TemporaryDirectory() as tmpdir:
        return subprocess.run(
            cmd,
            cwd=tmpdir,
            capture_output=True,
            text=True,
            check=False,
        )


def parse_list_rows(stdout: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for line in stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            raise AssertionError(f"Expected 3 tab-separated columns in --list output, got: {line!r}")
        rows.append((parts[0], parts[1], parts[2]))
    return rows


def load_index() -> list[dict[str, str]]:
    data = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    return data["templates"]


def parse_catalog() -> list[tuple[str, str]]:
    text = CATALOG_MD.read_text(encoding="utf-8")
    headings = [m.strip() for m in CATALOG_HEADING_RE.findall(text)]
    entries = [(tid.strip(), subject.strip()) for tid, subject in CATALOG_ENTRY_RE.findall(text)]
    if len(headings) != len(entries):
        matched_ids = {tid for tid, _ in entries}
        missing_subject = [h for h in headings if h not in matched_ids]
        raise AssertionError(
            f"Catalog headings without a 'Subject:' line on the next line: {missing_subject}"
        )
    return entries


def find_duplicates(items: list[str]) -> list[str]:
    counts = Counter(items)
    return sorted(item for item, count in counts.items() if count > 1)


def extract_skill_selection_guide(text: str) -> str:
    match = re.search(
        r"^## Email Selection Guide\n(?P<body>.*?)(?=^## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise AssertionError("Could not find '## Email Selection Guide' section in SKILL.md")
    return match.group("body")


def extract_decision_table_ids(text: str) -> list[str]:
    ids: list[str] = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        ids.extend(BACKTICK_ID_RE.findall(cells[1]))
    return ids


class TemplateDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.index = load_index()
        cls.catalog = parse_catalog()
        cls.list_result = run_list_cli()
        if cls.list_result.returncode != 0:
            raise AssertionError(
                f"render_email.py --list failed (exit {cls.list_result.returncode}): {cls.list_result.stderr}"
            )
        cls.cli_rows = parse_list_rows(cls.list_result.stdout)
        cls.listed_ids = {row[0] for row in cls.cli_rows}

    def test_cli_list_has_no_duplicates_and_matches_index(self) -> None:
        cli_ids = [row[0] for row in self.cli_rows]
        index_ids = [item["id"] for item in self.index]

        self.assertEqual(find_duplicates(cli_ids), [], "Duplicate IDs in render_email.py --list output")
        self.assertEqual(find_duplicates(index_ids), [], "Duplicate IDs in references/template-index.json")

        self.assertEqual(
            sorted(set(index_ids) - set(cli_ids)),
            [],
            "Template IDs in template-index.json missing from render_email.py --list",
        )
        self.assertEqual(
            sorted(set(cli_ids) - set(index_ids)),
            [],
            "Template IDs in render_email.py --list missing from template-index.json",
        )

        expected_rows = [(item["id"], item["stage"], item["subject"]) for item in self.index]
        self.assertEqual(self.cli_rows, expected_rows, "CLI --list rows do not match template-index.json")
        self.assertEqual(len(self.cli_rows), 52, "Expected 52 templates matching README")

    def test_cli_list_matches_catalog_headings_and_subjects(self) -> None:
        catalog_ids = [tid for tid, _ in self.catalog]
        cli_ids = [row[0] for row in self.cli_rows]

        self.assertEqual(find_duplicates(catalog_ids), [], "Duplicate headings in references/email-catalog.md")
        self.assertEqual(
            sorted(set(cli_ids) - set(catalog_ids)),
            [],
            "Template IDs in render_email.py --list missing from references/email-catalog.md",
        )
        self.assertEqual(
            sorted(set(catalog_ids) - set(cli_ids)),
            [],
            "Template headings in references/email-catalog.md missing from render_email.py --list",
        )

        catalog_subjects = dict(self.catalog)
        for tid, _stage, subject in self.cli_rows:
            with self.subTest(template_id=tid):
                self.assertEqual(
                    subject,
                    catalog_subjects[tid],
                    f"Subject mismatch for {tid}: --list={subject!r} vs catalog={catalog_subjects[tid]!r}",
                )

    def test_stage_filtering_matches_index(self) -> None:
        stages = sorted({item["stage"] for item in self.index})
        self.assertTrue(stages, "Expected at least one stage in template-index.json")

        for stage in stages:
            with self.subTest(stage=stage):
                result = run_list_cli(stage=stage)
                self.assertEqual(result.returncode, 0, f"--list --stage {stage} failed: {result.stderr}")
                rows = parse_list_rows(result.stdout)
                expected = [
                    (item["id"], item["stage"], item["subject"])
                    for item in self.index
                    if item["stage"] == stage
                ]
                self.assertEqual(rows, expected, f"Stage filter mismatch for stage={stage!r}")
                for tid, row_stage, _subject in rows:
                    self.assertEqual(row_stage, stage, f"Template {tid} returned wrong stage {row_stage!r}")

    def test_unknown_stage_returns_no_rows(self) -> None:
        result = run_list_cli(stage="nonexistent-stage-check")
        self.assertEqual(result.returncode, 0, f"--list with unknown stage failed: {result.stderr}")
        self.assertEqual(result.stdout, "", f"Expected no rows for unknown stage, got: {result.stdout!r}")

    def assert_refs_resolve(self, source: str, ref_ids: list[str]) -> None:
        self.assertTrue(ref_ids, f"No template references found in {source}")
        unresolved = sorted({tid for tid in ref_ids if tid not in self.listed_ids})
        if unresolved:
            details = ", ".join(unresolved)
            self.fail(f"Unresolved template reference(s) in {source}: {details}")

    def test_sequence_blueprints_references_resolve(self) -> None:
        text = BLUEPRINTS_MD.read_text(encoding="utf-8")
        refs = BACKTICK_ID_RE.findall(text)
        self.assert_refs_resolve("references/sequence-blueprints.md", refs)

    def test_decision_table_references_resolve(self) -> None:
        text = DECISION_TABLE_MD.read_text(encoding="utf-8")
        refs = extract_decision_table_ids(text)
        self.assert_refs_resolve("references/use-case-decision-table.md", refs)

    def test_skill_selection_guide_references_resolve(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        section = extract_skill_selection_guide(text)
        refs = BACKTICK_ID_RE.findall(section)
        self.assert_refs_resolve("SKILL.md (Email Selection Guide)", refs)


if __name__ == "__main__":
    unittest.main()
