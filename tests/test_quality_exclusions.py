"""Tests for protective exclusions in scripts/validate_quality.py."""

from __future__ import annotations

import configparser
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate_quality.py"

SPEC = importlib.util.spec_from_file_location("validate_quality", VALIDATOR_PATH)
assert SPEC is not None and SPEC.loader is not None
vq = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = vq
SPEC.loader.exec_module(vq)

MINIMAL_SKILL_MD = """\
---
name: sample-skill
description: Sample skill for exclusion tests.
version: 1.0.0
metadata:
  openclaw:
    skillKey: sample-skill
    homepage: https://github.com/CompleteTech-Skills/agentic-email-skill
    requires:
      bins:
        - python3
---

# Sample Skill
"""

PROTECTED_INVALID_FILES = {
    ".env": "NOT_A_REAL_ENV=placeholder\n",
    "nested/.env.local": "ALSO_INVALID=placeholder\n",
    "secrets.json": "{not valid json",
    "nested/secrets.json": "{also not valid json",
    "app_secret.ini": "[broken",
    "nested/db_secret.ini": "[still broken",
    "user_local.ini": "[broken local",
    "nested/service_local.ini": "[broken nested local",
}


def write_files(root: Path, mapping: dict[str, str]) -> None:
    for rel, content in mapping.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def write_minimal_bundle(root: Path, *, checkout: bool, clawhubignore: str | None = None) -> None:
    if checkout:
        (root / ".git").mkdir(exist_ok=True)
    write_files(
        root,
        {
            "SKILL.md": MINIMAL_SKILL_MD,
            "CLAW_HUB_PUBLISHING.md": "# Publishing\n",
            "config.json": '{"ok": true}\n',
            "nested/settings.ini": "[section]\nkey = value\n",
        },
    )
    if clawhubignore is not None:
        (root / ".clawhubignore").write_text(clawhubignore, encoding="utf-8")


class QualityExclusionsTests(unittest.TestCase):
    def _checkout_ignore_text(self) -> str:
        return (REPO_ROOT / ".clawhubignore").read_text(encoding="utf-8")

    def test_repo_clawhubignore_contains_all_required_and_protective_patterns(self) -> None:
        with mock.patch.object(vq, "ROOT", REPO_ROOT):
            patterns = vq.ignore_patterns()
        for required in vq.REQUIRED_CLAWHUBIGNORE_PATTERNS:
            self.assertIn(required, patterns)
        for protective in vq.PROTECTIVE_EXCLUSION_PATTERNS:
            self.assertIn(protective, patterns)
            self.assertIn(protective, vq.DEFAULT_CLAWHUBIGNORE_PATTERNS)
            self.assertIn(protective, vq.REQUIRED_CLAWHUBIGNORE_PATTERNS)

    def test_structured_parser_skips_protected_files_without_opening_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=self._checkout_ignore_text())
            write_files(root, PROTECTED_INVALID_FILES)

            opened_rels: list[str] = []
            real_read_text = Path.read_text
            real_open = Path.open

            def tracking_read_text(self_path: Path, *args: object, **kwargs: object) -> str:
                if self_path.is_relative_to(root):
                    opened_rels.append(self_path.relative_to(root).as_posix())
                return real_read_text(self_path, *args, **kwargs)  # type: ignore[arg-type]

            def tracking_open(self_path: Path, *args: object, **kwargs: object):
                if self_path.is_relative_to(root):
                    opened_rels.append(self_path.relative_to(root).as_posix())
                return real_open(self_path, *args, **kwargs)  # type: ignore[arg-type]

            with (
                mock.patch.object(vq, "ROOT", root),
                mock.patch.object(Path, "read_text", tracking_read_text),
                mock.patch.object(Path, "open", tracking_open),
            ):
                vq.parse_structured_files()

            self.assertIn("config.json", opened_rels)
            self.assertIn("nested/settings.ini", opened_rels)
            for protected_rel in PROTECTED_INVALID_FILES:
                self.assertNotIn(protected_rel, opened_rels)

    def test_malformed_ordinary_config_still_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=self._checkout_ignore_text())
            write_files(root, PROTECTED_INVALID_FILES)
            (root / "config.json").write_text("{broken json", encoding="utf-8")

            with mock.patch.object(vq, "ROOT", root):
                with self.assertRaises(json.JSONDecodeError):
                    vq.parse_structured_files()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=self._checkout_ignore_text())
            (root / "nested" / "settings.ini").write_text("[broken ini", encoding="utf-8")

            with mock.patch.object(vq, "ROOT", root):
                with self.assertRaises(configparser.Error):
                    vq.parse_structured_files()

    def test_bundle_exclusions_are_not_applied_to_structured_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=self._checkout_ignore_text())
            # preview/ is excluded from ClawHub bundles, but is not a protective filename rule.
            write_files(root, {"preview/broken.json": "{not valid json"})

            with mock.patch.object(vq, "ROOT", root):
                with self.assertRaises(json.JSONDecodeError):
                    vq.parse_structured_files()

    def test_checkout_bundle_excludes_protected_files_and_validates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=self._checkout_ignore_text())
            write_files(root, PROTECTED_INVALID_FILES)

            with mock.patch.object(vq, "ROOT", root):
                patterns = vq.ignore_patterns()
                candidates = {path.relative_to(root).as_posix() for path in vq.publish_candidate_files(patterns)}
                for protected_rel in PROTECTED_INVALID_FILES:
                    self.assertNotIn(protected_rel, candidates)
                self.assertIn("config.json", candidates)
                self.assertIn("nested/settings.ini", candidates)
                vq.validate_clawhub_bundle()

    def test_installed_defaults_exclude_protected_files_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # No .git and no .clawhubignore simulates an installed package.
            write_minimal_bundle(root, checkout=False, clawhubignore=None)
            write_files(root, PROTECTED_INVALID_FILES)

            with mock.patch.object(vq, "ROOT", root):
                patterns = vq.ignore_patterns()
                self.assertEqual(patterns, vq.DEFAULT_CLAWHUBIGNORE_PATTERNS)
                candidates = {path.relative_to(root).as_posix() for path in vq.publish_candidate_files(patterns)}
                for protected_rel in PROTECTED_INVALID_FILES:
                    self.assertNotIn(protected_rel, candidates)
                self.assertIn("config.json", candidates)
                self.assertIn("nested/settings.ini", candidates)
                vq.parse_structured_files()
                vq.validate_clawhub_bundle()

    def test_missing_clawhubignore_in_checkout_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_minimal_bundle(root, checkout=True, clawhubignore=None)

            with mock.patch.object(vq, "ROOT", root):
                with self.assertRaisesRegex(RuntimeError, r"\.clawhubignore is required"):
                    vq.validate_clawhub_bundle()

    def test_missing_each_protective_pattern_is_reported(self) -> None:
        base_lines = self._checkout_ignore_text().splitlines()
        for missing_pattern in vq.PROTECTIVE_EXCLUSION_PATTERNS:
            with self.subTest(missing_pattern=missing_pattern):
                filtered = "\n".join(line for line in base_lines if line.strip() != missing_pattern) + "\n"
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    write_minimal_bundle(root, checkout=True, clawhubignore=filtered)

                    with mock.patch.object(vq, "ROOT", root):
                        with self.assertRaises(RuntimeError) as ctx:
                            vq.validate_clawhub_bundle()
                        self.assertIn(missing_pattern, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
