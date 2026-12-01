# ICAM Resilience Factory

A reusable QA harness for release validation of distributed identity systems under controlled network disruption. Independent reference lab, not a Tactical ID product or assessment of its software.

**Status:** planning starter; no application, tests or deployment implemented yet.

## Start here (Windows / VS Code)
1. Extract this folder and open it in VS Code (`code .` from the folder, or File > Open Folder).
2. Read `docs/SPEC.md`, `docs/TEST_PLAN.md`, and `docs/LEARNING.md` (Milestone 1).
3. In the integrated PowerShell terminal, check the prerequisites:
   ```powershell
   git --version
   docker version
   k3d version
   kubectl version --client
   helm version
   python --version
   node --version
   npm --version
   ```
   Start Docker Desktop in Linux-container mode; use WSL2 if appropriate. Install missing tools using official links in `docs/SETUP.md`. Do not install a second cluster if one already meets the needs.
4. Initialize Git: `git init -b main` then `git add .` then `git commit -m "docs: establish ICAM QA project scope"` (configure Git identity if required).
5. Open Claude Code in this workspace. Paste the first prompt in `docs/AI_WORKFLOW.md`. It is intentionally restricted to milestone 1.
6. Run the commands Claude provides yourself. Review the diff with Codex, do the hands-on exercise and answer the checkpoint before moving on.

## Documents
| File | Purpose |
|---|---|
| `docs/RESEARCH.md` | Public evidence and company alignment |
| `docs/SPEC.md` | Product scope and acceptance criteria |
| `docs/ARCHITECTURE.md` | Lab design, policy and execution flows |
| `docs/TEST_PLAN.md` | Risk-based requirements and test cases |
| `docs/LEARNING.md` | Build-to-learn curriculum and checkpoints |
| `docs/INTERVIEW_PREP.md` | Questions and evidence to prepare |
| `docs/AI_WORKFLOW.md` | Initial Claude and Codex prompts |
| `docs/SETUP.md` | Tool setup and version policy |
| `docs/PROGRESS.md` | Actual milestone evidence and learning log |
| `CLAUDE.md`, `AGENTS.md` | Persistent AI guardrails |

## Definition of a useful demo
A viewer opens the release console, runs a predefined lab scenario, sees actual network and identity events, and compares a passing baseline against a deliberately faulty reference build. The release gate is computed from test evidence, not decorative UI data.

Use only your own isolated lab. Never connect to Tactical ID or a third-party service without explicit permission. Public demos use synthetic users and curated sandbox scenarios only.
