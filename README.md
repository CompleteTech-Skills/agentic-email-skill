<!-- showcase:banner:start -->
<p align="center">
  <img src="docs/images/banner.png" alt="agentic-email-skill by CompleteTech LLC" width="100%">
</p>
<!-- showcase:banner:end -->

<!-- showcase:nav:start -->
**CompleteTech LLC Skills** · [Start here](ONBOARDING.md) · [Agent instructions](SKILL.md) · [Skill library](https://github.com/CompleteTech-Skills/agentic-services-orchestrator-skill/blob/main/references/skill-family.md) · [Contributing](CONTRIBUTING.md)
<!-- showcase:nav:end -->

<div align="center">

# Agentic Email Skill

<!-- showcase:badges:start -->
![Language Python](https://img.shields.io/badge/language-Python-1E3A8A)
![Agent skill](https://img.shields.io/badge/agent%20skill-Claude%20%7C%20Codex-005ADD)
![License MIT](https://img.shields.io/badge/license-MIT-64748B)
<!-- showcase:badges:end -->

<!-- showcase:tagline:start -->
<!-- showcase:tagline:generated sha256=ef35d4a6ed7e5af7135093a4a3d075429a8e4425ca1b3ecfa622981072b30e48 -->
**Draft CompleteTech LLC sales and lifecycle email copy and sequences, rendered as branded PDFs.**
<!-- showcase:tagline:end -->

</div>

---

A CompleteTech LLC Codex skill for drafting agentic development outreach, sales, follow-up, delivery, retention, referral, and win-back emails.

## About

Part of the CompleteTech LLC agentic services skill library. It drafts individual emails and sequences for sales, delivery, retention, referral, and reactivation communication, then can render them as branded PDF and Markdown files. It does not replace specialist proposal, contract, invoice, delivery, or proof artifacts.

## OpenClaw / ClawHub Metadata

- Skill key: `agentic-email-skill`
- Version: `1.0.9`
- Homepage: https://github.com/CompleteTech-Skills/agentic-email-skill
- README: https://github.com/CompleteTech-Skills/agentic-email-skill#readme
- Runtime binary: `python3`
- Python packages from `requirements.txt`: `reportlab==4.5.1`, `pyyaml==6.0.3`, `pypdfium2==5.8.0`, `pillow==13.0.0` (the last two support optional PNG previews)
- Discovery tags: `latest`, `completetech`, `codex-skill`, `agentic-development`, `agentic-workflows`, `email`, `outreach`, `sales`, `pdf`, `pdf-generator`, `agent-skills`, `agentic-ai`
- License: MIT for repository code, templates, and documentation. The repository is prepared for ClawHub publishing; publishing requires explicit approval (see `CLAW_HUB_PUBLISHING.md`).
- Brand assets: CompleteTech LLC names, logos, seals, and brand assets are reserved. See `BRAND_ASSETS.md`.

## Workflow Diagram

Source: [assets/diagrams/workflow.mmd](assets/diagrams/workflow.mmd).

```mermaid
flowchart LR
  A[Audience and stage] --> B[Template or sequence choice]
  B --> C[Verified trigger, offer, proof, and CTA]
  C --> D[Draft email]
  D --> E{Human review needed?}
  E -->|Yes| F[Revise before sending]
  E -->|No| G[Ready-to-send copy]
  classDef source fill:#eef6ff,stroke:#3778c2,color:#102a43;
  classDef gate fill:#fff7e6,stroke:#c97a12,color:#3d2600;
  classDef output fill:#eefaf0,stroke:#2f8f46,color:#12351d;
  class A,B,C source;
  class E gate;
  class D,F,G output;
```

## What It Does

- Selects email templates by buyer context and decision stage.
- Drafts individual messages and multi-email sequences from supplied facts.
- Keeps the pitch focused on practical agentic workflow development: discovery, implementation, evaluation, approval gates, monitoring, documentation, and handoff.
- Renders drafts to branded PDF and Markdown, with an optional PNG preview.
- Includes 52 email templates across outbound, discovery, sales, and post-sale stages.
- Uses review, verification, and positioning guidance to keep drafts scoped and avoid unsupported claims.

## Contents

- `SKILL.md` - skill instructions, selection guidance, workflow, and boundaries.
- `ONBOARDING.md` - entry points for using the skill.
- `references/email-catalog.md` - 52 reusable email templates.
- `references/template-index.json` - template metadata used by the renderer.
- `references/use-case-decision-table.md` - template choices by use case.
- `references/sequence-blueprints.md` - cadence guidance.
- `references/positioning.md` - service positioning and guardrails.
- `scripts/render_email.py` - lists and fills email templates; can invoke the PDF renderer.
- `scripts/render_pdf.py` - renders supported Markdown content to PDF and can create a PNG montage.
- `scripts/validate_package.py` and `scripts/validate_quality.py` - package and quality checks.
- `assets/diagrams/workflow.mmd` - workflow source diagram.
- `assets/examples/` - committed Markdown, PDF, DOCX, and PNG example artifacts.
- `assets/logo.png`, `assets/logo-dark.png`, `assets/icon.png`, and `assets/social-preview.png` - image assets.
- `requirements.txt` - Python packages for PDF generation and optional previews.
- `pyproject.toml` - Ruff configuration.
- `agents/openai.yaml` - agent display name, short description, and default prompt.
- `skill-package.json` - package identity, entry points, and local network mode.
- `QUALITY.md`, `BRANDING.md`, `BRAND_ASSETS.md`, and `CLAW_HUB_PUBLISHING.md` - quality, brand, and publishing guidance.
- `LICENSE` - MIT license text.

## Quick Start

From the repository root, list available templates:

```bash
python3 scripts/render_email.py --list
```

Install the packages listed in `requirements.txt` to render PDFs. Then render a template with values; the default output is `output/<template>.pdf`:

```bash
pip install -r requirements.txt
python3 scripts/render_email.py --template cold-problem-pilot \
  --var prospect_name=Alex \
  --var company=Acme \
  --var trigger="the team is scaling support operations" \
  --var workflow="support triage"
```

To print the Markdown without making a PDF, add `--no-pdf`. Replace any remaining placeholders and verify recipient, offer, proof, and timing before use. The renderer does not send email.

## Example

<img src="assets/examples/example.png" alt="Outbound Email Sequence preview">

Example files: [Markdown](assets/examples/example.md) · [PDF](assets/examples/example.pdf) · [DOCX](assets/examples/example.docx).

**Outbound email sequence: 3-step cold cadence for a support-triage bottleneck at Northwind Trading Co.**

- Three drafts: cold operations bottleneck, workflow-map follow-up, and breakup.
- One clear CTA per email; polite opt-out on cold outbound.
- Drafts only — verify recipient and routing before sending.
- No fabricated metrics or client names.

The committed example artifacts use curated, realistic demonstration data for the Northwind Trading Co. support-triage pilot. Pass `--var key=value` to the renderer to fill template placeholders with your own facts.

Rebuild the PDF and PNG preview from the committed Markdown source. The command reads `example.md` and writes only the two outputs:

```bash
pip install -r requirements.txt
python3 scripts/render_pdf.py --markdown assets/examples/example.md \
  --out assets/examples/example.pdf --png assets/examples/example.png \
  --logo assets/logo.png --title "Outbound Email Sequence" \
  --doc-type "EMAIL DRAFTS — VERIFY BEFORE SENDING" \
  --subtitle "Prospect: <b>Northwind Trading Co.</b>" \
  --meta "SEQUENCE=PRO-OUT-014" --meta "STAGE=Cold outreach"
```

| Example artifact | Path |
|---|---|
| Markdown source | `assets/examples/example.md` |
| Branded PDF | `assets/examples/example.pdf` |
| PNG preview | `assets/examples/example.png` |

## Assets

`assets/logo.png` is the default renderer logo. `assets/diagrams/workflow.mmd` is the workflow diagram source. Example outputs are in `assets/examples/`.

## Brand Notes

Use a direct, concrete, low-hype tone. Present agentic development as bounded workflow implementation with human approval gates, evaluation examples, logging, monitoring, and handoff documentation. Do not invent client proof, metrics, regulated-use assurances, or legal claims.

## Runtime Permissions

| Area | Runtime behavior |
|---|---|
| Execution | Runs local Python scripts: `scripts/render_email.py`, `scripts/render_pdf.py`, and the validation scripts when explicitly invoked. |
| Reads | Reads the bundled template catalog and index, selected logo, references, and supplied template variables or Markdown input. |
| Writes | Writes PDF, PNG, or Markdown files to paths selected by command-line options; PDF defaults to `output/<template>.pdf`. |
| Network | Email drafting and document rendering do not require or use network access. |

| Not Included | Boundary |
|---|---|
| Email delivery | Does not send email, contact prospects, call mail-provider APIs, add tracking pixels, or approve outreach. |
| Credentials | Does not read mail credentials, API keys, browser sessions, or CRM tokens. |
| System changes | Does not create persistence, escalate privileges, run background services, or perform destructive file operations. |

## Network Boundary

The skill is local-only. It has no outbound network helpers, callbacks, mail-provider integrations, tracking pixels, or helper that posts email run metadata to an external service.

## License

Code, templates, and documentation are licensed under the MIT License. CompleteTech LLC names, logos, seals, and brand assets are reserved and are not licensed for reuse except to identify this project. See `LICENSE` and `BRAND_ASSETS.md`.

<!-- showcase:credit:start -->
<!-- generated-by: github-showcase-skill v=1.0.0 std=ct-std-v1 -->
<p align="center"><sub>README styled with <a href="https://github.com/CompleteTech-Skills/github-showcase-skill">github-showcase-skill</a> by CompleteTech LLC · <a href="https://github.com/CompleteTech-Skills/github-showcase-skill#quick-start">Get the skill</a></sub></p>
<!-- showcase:credit:end -->

<!-- showcase:footer:start -->
<p align="center">
  <a href="https://www.complete.tech">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/CompleteTech-Skills/github-showcase-skill/main/assets/brand/logo-dark.png">
      <img src="https://raw.githubusercontent.com/CompleteTech-Skills/github-showcase-skill/main/assets/brand/logo.png" alt="CompleteTech LLC" width="200">
    </picture>
  </a>
  <br>
  Built by <a href="https://www.complete.tech">CompleteTech LLC</a> · Innovation at Every Integration
</p>
<!-- showcase:footer:end -->
