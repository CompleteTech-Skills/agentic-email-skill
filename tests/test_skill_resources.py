"""Offline tests for SKILL.md resources, links, templates, and example variables."""

from __future__ import annotations

import importlib.util
import json
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate_quality.py"

SPEC = importlib.util.spec_from_file_location("validate_quality_resources", VALIDATOR_PATH)
assert SPEC is not None and SPEC.loader is not None
vq = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = vq
SPEC.loader.exec_module(vq)

RENDER_EMAIL_PATH = REPO_ROOT / "scripts" / "render_email.py"
RENDER_SPEC = importlib.util.spec_from_file_location("render_email_resources", RENDER_EMAIL_PATH)
assert RENDER_SPEC is not None and RENDER_SPEC.loader is not None
render_email = importlib.util.module_from_spec(RENDER_SPEC)
sys.modules[RENDER_SPEC.name] = render_email
RENDER_SPEC.loader.exec_module(render_email)


def _skill_text() -> str:
    return (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")


def _extract_code_blocks(text: str) -> list[str]:
    return re.findall(r"```bash\n(.*?)```", text, re.DOTALL)


def _join_continuations(block: str) -> list[str]:
    lines: list[str] = []
    current = ""
    for raw in block.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            current += stripped[:-1] + " "
        else:
            current += stripped
            lines.append(current.strip())
            current = ""
    if current.strip():
        lines.append(current.strip())
    return lines


def _write_minimal_repo(root: Path, homepage: str | None) -> None:
    (root / ".git").mkdir(exist_ok=True)
    ignore_text = (REPO_ROOT / ".clawhubignore").read_text(encoding="utf-8")
    (root / ".clawhubignore").write_text(ignore_text, encoding="utf-8")
    (root / "CLAW_HUB_PUBLISHING.md").write_text("# Publishing\n", encoding="utf-8")
    homepage_line = f"    homepage: {homepage}\n" if homepage is not None else ""
    (root / "SKILL.md").write_text(
        "---\n"
        "name: agentic-email-skill\n"
        "description: Test skill.\n"
        "version: 1.0.9\n"
        "metadata:\n"
        "  openclaw:\n"
        "    skillKey: agentic-email-skill\n"
        f"{homepage_line}"
        "    requires:\n"
        "      bins:\n"
        "        - python3\n"
        "---\n\n"
        "# Test\n",
        encoding="utf-8",
    )


class SkillMetadataAlignmentTests(unittest.TestCase):
    def test_canonical_repository_metadata_and_onboarding_links(self) -> None:
        canonical_repo = "CompleteTech-Skills/agentic-email-skill"
        canonical_url = f"https://github.com/{canonical_repo}"

        manifest = json.loads((REPO_ROOT / "skill-package.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["repository"], canonical_repo)

        with mock.patch.object(vq, "ROOT", REPO_ROOT):
            fm = vq.frontmatter()
            self.assertEqual(fm["metadata"]["openclaw"]["homepage"], canonical_url)
            vq.validate_clawhub_bundle()

        onboarding = (REPO_ROOT / "ONBOARDING.md").read_text(encoding="utf-8")
        self.assertIn(f"git clone {canonical_url}.git agentic-email-skill", onboarding)
        self.assertIn(
            "https://github.com/CompleteTech-Skills/agentic-services-orchestrator-skill/blob/main/references/skill-family.md",
            onboarding,
        )
        self.assertNotIn("CompleteTech-LLC", onboarding)

    def test_validate_quality_rejects_unrelated_owners_and_repositories(self) -> None:
        invalid_homepages = [
            None,
            "",
            "https://github.com/CompleteTech-LLC/agentic-email-skill",
            "https://github.com/other-org/agentic-email-skill",
            "https://github.com/CompleteTech-Skills/other-skill",
            "https://github.com/CompleteTech-Skills/agentic-email-skill/",
            "https://github.com/CompleteTech-Skills/agentic-email-skill/extra",
        ]
        for bad_homepage in invalid_homepages:
            with self.subTest(homepage=bad_homepage):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    _write_minimal_repo(root, bad_homepage)
                    with mock.patch.object(vq, "ROOT", root):
                        with self.assertRaisesRegex(RuntimeError, r"metadata\.openclaw\.homepage"):
                            vq.validate_clawhub_bundle()


class SkillResourcesTests(unittest.TestCase):
    def test_referenced_local_sources_exist_in_checkout(self) -> None:
        text = _skill_text()
        referenced = set(re.findall(r"`((?:references|scripts|assets)/[A-Za-z0-9_./-]+)`", text))
        self.assertGreater(len(referenced), 0)
        for rel in sorted(referenced):
            with self.subTest(path=rel):
                target = REPO_ROOT / rel
                self.assertTrue(target.exists(), f"Missing referenced local resource: {rel}")

    def test_template_ids_and_example_vars_match_catalog(self) -> None:
        text = _skill_text()
        index_data = json.loads((REPO_ROOT / "references" / "template-index.json").read_text(encoding="utf-8"))
        index_ids = {item["id"] for item in index_data["templates"]}

        # Check all template IDs listed in the Email Selection Guide table.
        section_match = re.search(
            r"## Email Selection Guide\n(.*?)\n## Quality Rules",
            text,
            re.DOTALL,
        )
        self.assertIsNotNone(section_match)
        guide_ids = re.findall(r"`([a-z0-9-]+)`", section_match.group(1))
        self.assertGreater(len(guide_ids), 0)
        for template_id in guide_ids:
            with self.subTest(guide_template=template_id):
                self.assertIn(template_id, index_ids)
                render_email.extract_template(template_id)

        # Check all render_email.py commands in bash blocks.
        commands: list[list[str]] = []
        for block in _extract_code_blocks(text):
            for cmd in _join_continuations(block):
                if "scripts/render_email.py" in cmd:
                    commands.append(shlex.split(cmd))

        self.assertTrue(any("--no-pdf" in cmd for cmd in commands), "Expected a --no-pdf example in SKILL.md")
        for tokens in commands:
            if "--template" not in tokens:
                continue
            template_id = tokens[tokens.index("--template") + 1]
            with self.subTest(command_template=template_id):
                self.assertIn(template_id, index_ids)
                body = render_email.extract_template(template_id)
                placeholders = set(re.findall(r"\{([a-zA-Z0-9_]+)\}", body))
                for idx, tok in enumerate(tokens):
                    if tok == "--var" and idx + 1 < len(tokens):
                        key = tokens[idx + 1].split("=", 1)[0].strip()
                        self.assertIn(
                            key,
                            placeholders,
                            f"Example --var {key} is not a placeholder in {template_id} ({sorted(placeholders)})",
                        )

    def test_rendering_guidance_covers_fallback_and_new_pdf_output(self) -> None:
        text = _skill_text()
        self.assertIn("checkout-only", text.lower())
        self.assertIn("assets/examples/example.md", text)
        self.assertIn("output/example-preview.pdf", text)
        self.assertIn("CT", text)
        self.assertIn("--no-pdf", text)
        self.assertNotIn("client_name", text)


if __name__ == "__main__":
    unittest.main()
