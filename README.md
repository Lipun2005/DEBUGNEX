# DEBUGNEX — AI-Powered Code Debugging Platform

> **College AI Capstone Project**
> Assigned through the college by **MOHS10 Technology**.

DEBUGNEX is a web-based AI-assisted debugging platform designed to help developers understand programming errors, investigate likely root causes, and review suggested fixes. It combines rule-based static analysis with a Gemini-powered analysis service and presents results through an interactive dashboard and downloadable reports.

> **Project status:** Deployed application; features and limitations are described below. This README should be checked against the final repository and live deployment before submission.

## Live Application

- **Production URL:** https://debugnex.vercel.app/
- **Public GitHub repository:** https://github.com/Lipun2005/DEBUGNEX

If either URL changes, update it here before submitting.

## Problem Statement

Debugging can be time-consuming, especially when an error message does not clearly explain the underlying cause. Developers may need to inspect source code, identify the failing operation, understand type or logic mismatches, and decide how to correct the issue.

DEBUGNEX aims to make this process easier by combining deterministic analysis with AI-generated explanations and fix recommendations.

## Target Users

- Students learning programming and debugging.
- Developers investigating errors in supported source code.
- Teams that want a structured explanation and report for a detected issue.

## Key Features

- User authentication, analysis history, and email OTP password reset (when SMTP is configured).
- Rule-based code analysis for supported error patterns.
- Gemini API-assisted diagnosis and explanations.
- Gemini-assisted regression-test suggestions when the free-tier API is available, with rule-based fallback when it is unavailable or rate-limited.
- Hybrid analysis response when a usable Gemini result is returned.
- Suggested fixes and corrected-code recommendations when available.
- Diagnostic file, line, and source-context information when it can be identified, including supported compiler and stack-trace formats.
- Prevention tips.
- Downloadable PDF analysis reports.
- ZIP project intake for Python, JavaScript/TypeScript, Java, C/C++, C#, Go, Rust, PHP, Ruby, Kotlin, Swift, Dart, Scala, shell, R, Lua, Perl, Elixir, Haskell, and common web/config files; diagnostic depth varies by language.
- Project-analysis and VS Code-related workflows included in the repository.

### Important limitations

- DEBUGNEX does **not** execute arbitrary submitted Python code as part of the analysis workflow.
- Generated regression tests may be manual suggestions; they are not necessarily executed automatically.
- A suggested fix must not be treated as verified unless the application explicitly reports a successful verification result.
- Diagnostic locations and confidence values depend on the available source and analysis method; they are not guarantees of correctness.
- Rule coverage is pattern-based and language-dependent. DEBUGNEX cannot guarantee detection or repair of every possible compile-time, runtime, framework, or business-logic error.

## Technology Stack

The current project uses the following technologies, based on the implemented application:

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite 8 |
| UI and Markdown | Lucide React, React Markdown, Remark GFM |
| Backend API | Python, FastAPI, Pydantic |
| AI analysis | Google Gemini API, rule-based analysis |
| Database | PostgreSQL, Psycopg 3, SQLite fallback |
| Code analysis | Tree-sitter, JavaScript and TypeScript grammars |
| PDF reports | ReportLab |
| VS Code extension | TypeScript, VS Code Extension API |
| Deployment | Vercel |
| Security auditing | npm audit, pip-audit, Gitleaks |
| Source control | Git and GitHub |

## Architecture Overview

```text
Developer
   |
   v
React + TypeScript frontend (Vite)
   |
   | HTTPS / same-origin /api requests
   v
FastAPI backend
   |
   +--> Rule-based analyzer
   |
   +--> Gemini analysis service
   |       |
   |       +--> Google Gemini API
   |
   +--> PostgreSQL
   |
   +--> Report generation (PDF)
   |
   v
Structured analysis response
   |
   v
Dashboard / analysis history / report download
```

The backend first runs the existing analyzer. It then requests Gemini analysis. When a usable Gemini result is returned, the backend merges the AI result with diagnostic location fields from the original analysis and marks the engine as `hybrid-gemini`. If Gemini does not return a usable result, the backend uses the rule-based result and identifies the fallback state.

## Team Members and Roles

The team-member names, GitHub handles, and responsibilities are listed below. Only claim contributions that each member actually completed.

| Member | GitHub handle | Project responsibility |
|---|---|---|
| Dolagobinda Mahala | `Lipun2005` | AI debugging engine and overall integration |
| Jyotshnarani Sahoo | `Jyotshna2005` | Testing and verification |
| Sibani Padhi | `sibani21` | Copilot, VS Code extension, and reports |
| G. Vikram | `gvikram22` | Frontend, dashboard, login, and UX |
| Saipriya Sahoo | `saipriya363` | Backend and database |

> Commit history must accurately reflect who performed each contribution. Do not attribute work to a member who did not perform it.

## AI-Assisted Development and Skill File

The project uses AI-assisted development to support implementation, debugging, code review, and documentation. The shared project guidance is maintained in [`skills/SKILL.md`](skills/SKILL.md).

The skill file describes project context, architecture conventions, AI prompting and guardrails, security requirements, and verification expectations. It is intended to guide contributors and AI coding tools consistently; it does not replace human review or testing.

## Local Setup

### Prerequisites

- Git
- Node.js and npm
- Python version compatible with the backend dependencies
- Access to a PostgreSQL database
- A Google Gemini API key if Gemini-powered analysis is to be enabled

### 1. Clone the repository

```bash
git clone https://github.com/Lipun2005/DEBUGNEX.git
cd DEBUGNEX
```

### 2. Configure environment variables

The backend environment template is located at `backend/.env.example`.

Create your local environment file:

```powershell
Copy-Item backend/.env.example backend/.env
```

Configure the required values in `backend/.env`:

- `DATABASE_URL` — PostgreSQL connection string. If not configured, the application can use SQLite.
- `GEMINI_API_KEY` — Google Gemini API key for AI-powered analysis.
- `GEMINI_MODEL` — Gemini model identifier.
- `DEBUGNEX_AUTH_SECRET` — A long, randomly generated authentication secret.
- `DEBUGNEX_CORS_ORIGINS` — Allowed frontend origins.
- `DEBUGNEX_DB_PATH` — SQLite database path when SQLite is used.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` — optional SMTP settings for email OTP password reset. Gmail users can use a free App Password with two-step verification enabled; store it only in private environment variables, never in Git.

Never commit `backend/.env` or expose real API keys and secrets. Keep `backend/.env.example` limited to placeholder values.

### 3. Install frontend dependencies

```bash
npm --prefix frontend install
```

### 4. Install backend dependencies

Create and activate a virtual environment, then install the backend requirements.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 5. Start the backend

From the repository root, activate the virtual environment and run:

```bash
uvicorn app.main:app --app-dir backend --reload
```

The backend will start using the FastAPI application in `backend/app/main.py`.
### 6. Start the frontend

In a second terminal:

```bash
npm --prefix frontend run dev
```

Open the local URL printed by Vite in the terminal.

## Testing and Build Checks

### Verified Checks

| Check | Result |
|---|---|
| Frontend production build | Passed |
| VS Code extension compilation | Passed |
| Backend dependency audit | No known vulnerabilities |
| Frontend dependency audit | Zero vulnerabilities |
| VS Code extension dependency audit | Zero vulnerabilities |
| Gitleaks source and Git history scans | No leaks detected in scanned areas |
| Live application incognito test | Passed |

**Verification status:** A GitHub Actions CI workflow is configured to run automated backend regression tests. Submitted code is not executed automatically for safety; static verification results must not be described as proof of runtime correctness.

Run the checks supported by the current repository before submitting. The following commands were used during development:

```bash
npm --prefix frontend run build
python -m pytest backend/tests -q
npm --prefix frontend run lint
npm --prefix vscode-extension run compile
git diff --check
```

Some commands may depend on optional packages or scripts being present. Confirm each command in the current `package.json` files and repository before claiming that it passed. Record actual test output and date in the submission notes.

## Security and Responsible Use

- Keep API keys, database credentials, and authentication secrets on the backend.
- Never commit `.env` files or real secrets.
- Validate and limit user-supplied input on the server.
- Use HTTPS for public deployment.
- Restrict backend CORS origins to the required frontend domains.
- Audit dependencies and resolve all Critical and High severity findings before submission.
- Do not execute untrusted submitted code on the application server.
- Treat AI-generated explanations and fixes as recommendations that require review and testing.
- Do not claim that a fix is verified unless the relevant tests were actually run and passed.

## Screenshots

The following screenshots show the main DEBUGNEX application interfaces and features.

### Authentication
![Login](docs/screenshots/login.png)
![Register](docs/screenshots/register.png)

### Dashboard and Debugging
![Dashboard](docs/screenshots/dashboard.png)
![Code Debugging](docs/screenshots/debug.png)
![Project Analyzer](docs/screenshots/project-analyzer.png)

### AI Assistant and Reports
![AI Assistant](docs/screenshots/ai-assistant.png)
![Analysis History](docs/screenshots/history.png)
![Reports](docs/screenshots/reports.png)
![Analytics](docs/screenshots/analytics.png)

### VS Code Extension
![VS Code Extension](docs/screenshots/vscode-extension.png)
## Acknowledgement

Developed as a college AI Capstone Project assigned through the college by MOHS10 Technology.
