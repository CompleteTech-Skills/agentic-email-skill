# Agent Metadata (`agents/`)

This directory holds host-specific metadata for `agentic-email-skill`.

## Codex Invocation Policy (`openai.yaml`)

`agents/openai.yaml` configures how Codex surfaces and invokes this skill:

- **`policy.allow_implicit_invocation: false`** keeps invocation explicit in Codex. The skill is intended to be called intentionally rather than triggered automatically from general prompts.
- **`interface`** defines the Codex UI metadata:
  - `display_name`: `"Agentic Email Skill"`
  - `short_description`: `"Draft agentic development sales emails"`
  - `default_prompt`: `"Use $agentic-email-skill to create a tailored outbound and follow-up email sequence for agentic development services."`

## Cross-Harness Scope and Untested Hosts

`agents/openai.yaml` is a Codex configuration file. That setting alone cannot establish invocation enforcement in other agent hosts, including:

- Claude Code
- Copilot CLI
- Hermes
- OpenClaw
- OpenCode
- Pi

Behavior in those hosts is **untested here**. This repository makes no claims about whether or how those hosts load, ignore, or enforce `agents/openai.yaml`.

## Synthetic Example: Explicit Request and Safe Draft-Only Outcome

The following example uses synthetic placeholder data only (no real people, companies, email addresses, or domains).

**Synthetic explicit request:**

```text
Use $agentic-email-skill to draft a short outbound email and one follow-up
for Alex (Operations Lead, Northwind Trading Co.) about a small pilot for
support triage. Keep it concise, plain-spoken, and review-ready.
```

**Safe draft-only outcome:**

- Produces a review-ready local draft (such as a Markdown file or branded PDF artifact) with subject lines, email body text, and placeholders flagged for review.
- Sends no email.
- Calls no mail-provider APIs.
- Grants no approval to send or route any message externally.

## Portable Instructions (Any Host)

Regardless of which host you use:

1. **Invoke explicitly** by selecting the skill using its activation key `agentic-email-skill` (for example, `$agentic-email-skill` in Codex).
2. **Consult [`SKILL.md`](../SKILL.md)** for the full workflow, template selection guidance, boundaries, and local-only behavior.
3. **Review before acting externally** by verifying all facts, recipient details, routing, and explicit sending approval before taking any separate external action outside this skill.
