# Project brief

> For Lithic's `creative-director`. Target project: `D:\Aiszxen`.
> Fields marked ⟨proposed⟩ are my suggestions drawn from the repo — edit before running Lithic.
> Nothing here may invent findings, severities, clients or numbers: those come from the engine at runtime.

## Project
- Name*: Aiszxen Engagement Dashboard
- One-sentence purpose*: A self-hosted web GUI for running and watching authorised penetration-test
  engagements that Aiszxen already drives from the CLI — managing targets and scope, launching and
  live-monitoring recon/enumeration/offensive runs, approving or denying intrusive actions, and reading
  findings backed by their evidence.
- Existing site/repo (path or URL): `D:\Aiszxen` (https://github.com/Hyaczin/Aiszxen). No GUI today; the
  product is a Python CLI (`pentest.py`) plus Jinja2-rendered Markdown/HTML/JSON reports.
- Existing stack (framework, styling, hosting): Backend is Python 3.11+, stdlib + PyYAML + Jinja2, data in
  SQLite, evidence on disk, offline-first on Parrot Security OS. ⟨proposed⟩ new backend seam: FastAPI over the
  existing orchestrator + `ReportBuilder.build()` JSON model, with SSE/WebSocket for live run state. Frontend
  is greenfield.

## Audience
- Primary audience*: A single authorised penetration tester / HTB-Academy and lab operator working on Parrot
  OS. Technical, security-literate, keyboard-driven, often mid-engagement with a VPN up and a live run going.
- What they need to do or learn on the site*: add a target and put it in scope; start a run; watch progress
  live (an exploration graph filling in, a streaming log, per-service status); approve or deny intrusive
  actions quickly from a queue; read findings with severity/confidence and open the evidence behind each one;
  see the coverage ledger (what was checked, including checks that found nothing); export/compare reports.
- Secondary audiences: a reviewer reading a completed engagement afterward (read-only, evidence-first).

## Brand
- Personality (3–6 words)*: ⟨proposed⟩ instrument-grade, precise, calm-under-load, trustworthy, evidence-first.
- Existing identity to keep (logo, colours, type, accent): logo at `docs/assets/logo.svg`. Accent cues already
  in use (README badges): terracotta/rust `#8c4f33`, amber `#f59e0b`; supporting python-blue `#3776ab`, parrot
  cyan `#05a5c4`. Dark-first. Treat these as a starting palette, not a mandate.
- Must avoid (imagery, clichés, colours): hacker kitsch (matrix rain, skulls, glitch text, neon-green-on-black
  "terminal" theming as decoration); AI-generic defaults (purple→blue gradients, glassmorphism, bento grids,
  glow, decorative 3D). This is an instrument, not a movie prop.
- Reference sites liked / disliked, and why: *Functional* references — Artex and Redamon (autonomous-pentest
  dashboards): we want their legibility of a live agent run, without a fire-and-forget, no-guardrails feel.
  ⟨proposed⟩ liked for *tone*: calm high-density observability tools (Grafana done restrained; Linear's quiet
  confidence). The product's honest differentiator is the **approval gate as a first-class, satisfying UI** —
  it feels autonomous while a human stays in the loop on anything intrusive.

## Content
- Pages*:
  1. **Overview** — engagements, each with target count, open-finding counts by severity, last activity.
  2. **Engagement** — targets in scope, aggregate findings, coverage, recent runs; "start run" entry.
  3. **Target** — hosts/ports/services, findings, evidence, run history, scope record.
  4. **Live run** — the centrepiece: exploration graph growing in real time, streaming log, phase/worker
     status, and the inline approval queue.
  5. **Approval queue** — intrusive-intent cards (type, target, risk) to approve/deny; auto-run low-risk tier
     shown as it happens.
  6. **Findings** — filterable by severity/confidence/service, each linked to evidence.
  7. **Evidence** — view a finding's backing files (text, nmap/script output, screenshots).
  8. **Reports** — render/export (MD/HTML/JSON), and `compare` between runs.
  9. **Scope & settings** — include/exclude rules (exclusions win), engagement config.
- Primary call to action*: during a live run, **approve or deny the next proposed action**; outside a run,
  **start a run** on an in-scope target.
- Content that exists vs still to be written: the data model is real and already produced by the engine —
  findings carry severity, confidence and classification; the coverage ledger and the full report JSON exist.
  UI copy (empty/error/approval states, risk explanations) is to be written.
- Assets available (photos, video, 3D, illustrations): logo SVG only. No photography; no stock. Iconography
  and any data-viz are to be designed. Prefer an icon set over illustration.
- Facts that must not be invented (claims, clients, numbers): never fabricate findings, severities, scores,
  host/credential data or client names; all come from the engine. Redaction of secrets must be preserved in
  any view. Scope rules are authoritative and exclusions always win — the UI must never imply something is in
  scope when it is not.

## Constraints
- Motion intensity* (none / subtle / moderate / expressive), or a ratio: ⟨proposed⟩ "85% calm, 15% motion".
  Motion is reserved for jobs: the exploration graph growing, approval cards entering/leaving, status
  transitions, and log streaming. No decorative motion. Every animation needs a reduced-motion equivalent.
- Breakpoints / devices to support: desktop-first (operator at a workstation, often dense multi-pane views),
  usable down to ~768px; graceful, not optimised, at 320px.
- Accessibility target: WCAG 2.2 AA. Full keyboard operation (speed matters to this operator), visible focus,
  correct semantics, and it must hold in both light and dark themes. Dark is the default.
- Performance budget (LCP, JS size), if any: ⟨proposed targets⟩ served from localhost — LCP < 1.5s, INP < 200ms,
  initial route JS < ~150KB gzipped, live updates via SSE/WebSocket (no polling storms), graph stays smooth to
  a few hundred nodes.
- Stack constraints (must use / must not use): ⟨proposed⟩ must run fully offline / self-hosted — no CDN, fonts
  and assets bundled; must consume the existing report-JSON model / FastAPI API rather than re-querying SQLite
  from the browser; must theme light + dark. Recommended frontend: React + Vite + TypeScript + Tailwind +
  Motion, React Flow for the graph, radix primitives (no heavy UI kit). Open to the creative director's
  judgement on the frontend specifics within these limits.
- Deadline / effort budget: ⟨unknown — iterative⟩. Build in phases; first a static/read-only dashboard over an
  existing report, then live run + approval queue.
