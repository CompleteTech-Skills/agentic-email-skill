"""Policy and portability contract tests for agents/openai.yaml and agents/README.md."""

import json
import re
import unittest
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_ROOT / "skill-package.json"
OPENAI_POLICY_PATH = REPO_ROOT / "agents" / "openai.yaml"
AGENTS_README_PATH = REPO_ROOT / "agents" / "README.md"

EXPECTED_SKILL_NAME = "agentic-email-skill"
REQUIRED_INTERFACE_FIELDS = ("display_name", "short_description", "default_prompt")
OTHER_HARNESSES = ("Claude Code", "Copilot CLI", "Hermes", "OpenClaw", "OpenCode", "Pi")
PORTABLE_INSTRUCTION_TERMS = ("explicit", "facts", "recipient", "routing", "approval")


def activation_token_pattern(skill_name: str) -> re.Pattern[str]:
    """Return a regex matching $<skill_name> as a standalone activation token."""
    return re.compile(rf"(?<![A-Za-z0-9_-])\${re.escape(skill_name)}(?![A-Za-z0-9_-])")


def has_activation_token(text: str, skill_name: str) -> bool:
    """Return True if text contains the exact $<skill_name> whole token."""
    return activation_token_pattern(skill_name).search(text) is not None


def validate_openai_config(data: Any, skill_name: str) -> list[str]:
    """Validate parsed agents/openai.yaml mapping without side effects."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["agents/openai.yaml must parse to a YAML mapping"]

    policy = data.get("policy")
    if not isinstance(policy, dict):
        errors.append("policy must be a mapping")
    elif "allow_implicit_invocation" not in policy:
        errors.append("policy.allow_implicit_invocation is required")
    else:
        allow_implicit = policy["allow_implicit_invocation"]
        if type(allow_implicit) is not bool or allow_implicit is not False:
            errors.append("policy.allow_implicit_invocation must be boolean false")

    interface = data.get("interface")
    if not isinstance(interface, dict):
        errors.append("interface must be a mapping")
        return errors

    for field in REQUIRED_INTERFACE_FIELDS:
        value = interface.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"interface.{field} must be a non-empty string")

    default_prompt = interface.get("default_prompt")
    if isinstance(default_prompt, str) and not has_activation_token(default_prompt, skill_name):
        errors.append(f"interface.default_prompt must contain the exact token ${skill_name}")

    return errors


def has_readme_comment(raw_text: str) -> bool:
    """Return True if raw YAML text contains a comment referencing agents/README.md."""
    return any(
        re.search(r"(?:^|\s)#.*agents/README\.md", line) is not None
        for line in raw_text.splitlines()
    )


class AgentPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertIsInstance(manifest, dict)
        self.skill_name = manifest.get("skill_name")
        self.assertEqual(self.skill_name, EXPECTED_SKILL_NAME)

    def test_openai_yaml_policy_and_interface(self) -> None:
        raw_text = OPENAI_POLICY_PATH.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text)

        self.assertIsInstance(data, dict)
        self.assertEqual(validate_openai_config(data, self.skill_name), [])

        policy = data["policy"]
        self.assertIsInstance(policy, dict)
        self.assertIs(type(policy["allow_implicit_invocation"]), bool)
        self.assertIs(policy["allow_implicit_invocation"], False)

        interface = data["interface"]
        for field in REQUIRED_INTERFACE_FIELDS:
            with self.subTest(field=field):
                self.assertIsInstance(interface[field], str)
                self.assertTrue(interface[field].strip())

        self.assertTrue(has_activation_token(interface["default_prompt"], self.skill_name))

    def test_openai_yaml_comment_points_to_readme(self) -> None:
        raw_text = OPENAI_POLICY_PATH.read_text(encoding="utf-8")
        self.assertTrue(
            has_readme_comment(raw_text),
            "agents/openai.yaml must include a YAML comment pointing to agents/README.md",
        )

    def test_policy_helper_allow_and_deny_cases(self) -> None:
        valid_config: dict[str, Any] = {
            "interface": {
                "display_name": "Agentic Email Skill",
                "short_description": "Draft agentic development sales emails",
                "default_prompt": f"Use ${self.skill_name} to draft an email sequence.",
            },
            "policy": {
                "allow_implicit_invocation": False,
            },
        }
        self.assertEqual(validate_openai_config(valid_config, self.skill_name), [])

        invalid_policy_values: list[tuple[str, dict[str, Any]]] = [
            ("true_bool", {"allow_implicit_invocation": True}),
            ("string_false", {"allow_implicit_invocation": "false"}),
            ("int_zero", {"allow_implicit_invocation": 0}),
            ("missing_key", {}),
        ]
        for label, policy in invalid_policy_values:
            with self.subTest(policy_case=label):
                candidate = {
                    "interface": dict(valid_config["interface"]),
                    "policy": policy,
                }
                self.assertTrue(validate_openai_config(candidate, self.skill_name))

        invalid_prompts = [
            ("missing_token", "Draft a tailored outbound email sequence."),
            ("mismatched_key", "Use $other-email-skill to draft an email sequence."),
            ("prefix_suffix_collision", f"Use ${self.skill_name}-extra to draft an email sequence."),
        ]
        for label, prompt in invalid_prompts:
            with self.subTest(prompt_case=label):
                candidate = {
                    "interface": {
                        **valid_config["interface"],
                        "default_prompt": prompt,
                    },
                    "policy": dict(valid_config["policy"]),
                }
                self.assertTrue(validate_openai_config(candidate, self.skill_name))

    def test_agents_readme_contract(self) -> None:
        self.assertTrue(AGENTS_README_PATH.is_file(), "agents/README.md must exist")
        text = AGENTS_README_PATH.read_text(encoding="utf-8")
        lower = text.lower()

        for required_ref in ("agents/openai.yaml", "allow_implicit_invocation: false", "SKILL.md"):
            with self.subTest(reference=required_ref):
                self.assertIn(required_ref, text)

        self.assertTrue(
            has_activation_token(text, self.skill_name),
            f"agents/README.md must include the exact activation token ${self.skill_name}",
        )
        self.assertRegex(text, re.compile(r"\bdraft[- ]only\b", re.IGNORECASE))
        self.assertRegex(
            text,
            re.compile(
                r"\b(?:does|do)\s+not\s+send(?:\s+any)?\s+email\b"
                r"|\bnever\s+sends?\s+(?:an?\s+)?email\b"
                r"|\bsends?\s+no\s+email\b",
                re.IGNORECASE,
            ),
        )

        # Ensure documented interface metadata in agents/README.md matches agents/openai.yaml
        openai_data = yaml.safe_load(OPENAI_POLICY_PATH.read_text(encoding="utf-8"))
        for field in REQUIRED_INTERFACE_FIELDS:
            with self.subTest(documented_interface_field=field):
                self.assertIn(openai_data["interface"][field], text)

        for harness in OTHER_HARNESSES:
            with self.subTest(harness=harness):
                pattern = re.compile(rf"\b{re.escape(harness)}\b")
                self.assertRegex(text, pattern)

        self.assertIn("codex", lower)
        self.assertIn("untested", lower)
        self.assertRegex(
            lower,
            re.compile(r"\b(?:cannot|can't|does not|do not)\b.{0,100}\b(?:enforce|enforcement|establish|guarantee)\b"),
        )

        for term in PORTABLE_INSTRUCTION_TERMS:
            with self.subTest(portable_term=term):
                self.assertRegex(lower, re.compile(rf"\b{re.escape(term)}\b"))


if __name__ == "__main__":
    unittest.main()
