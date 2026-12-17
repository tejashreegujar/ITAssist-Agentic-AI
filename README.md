# ITAssist-Agentic-AI

**Project 3 — AI Operations Assistant Using Agentic AI**

[Launch live application](https://itassist-ui-production.up.railway.app/) · [Quick start](#quick-start-live-demo) · [Dashboard walkthrough](#dashboard-walkthrough) · [Test scenarios](#guided-test-scenarios) · [Local setup](#setup-instructions-windows-powershell)

An enterprise-oriented portfolio application for IT troubleshooting, support ticket management and governed AI actions.

## Quick start: live demo

1. Open [the Railway dashboard](https://itassist-ui-production.up.railway.app/).
2. Sign in as `EMP1024` using the password supplied privately by the project owner. The cloud account has the **employee** role. No API key or installation is required for the evaluator.
3. Open **AI Assistant** and enter `How do I reset my VPN password?`.
4. Review the answer, then open **Diagnostics** to inspect the routing trace if available to your role.
5. Follow the guided tests below. Sign out when finished.

The hosted demo depends on Railway credits and LLM availability. Never enter real employee information, passwords or confidential support data into demo prompts. Administrator-only screens require a separately provisioned authorized account; the cloud employee account is not an administrator.

## Cloud deployment

```mermaid
flowchart TD
 U[Browser / evaluator] -->|HTTPS| UI[Railway itassist-ui :8501]
 UI -->|Private HTTP| API[Railway itassist-api :8000]
 API --> G[LangGraph supervisor and tools]
 G --> DB[(SQLite data directory)]
 G --> L[OpenAI or Gemini]
```

| Service | Configuration |
|---|---|
| Frontend | Streamlit, public HTTPS, healthcheck `/_stcore/health` |
| Backend | FastAPI, private networking, healthcheck `/health/ready` |
| Deployment branch | `deployment/railway` |
| Storage | Intended persistent mount `/opt/itassist/data`; verify mount before redeploying or restarting |
| Runtime | Docker, application UID 10001 |
| Provider secrets | Backend environment only |

Both service healthchecks and employee provisioning were reported successful. The evaluator checklist was marked complete by the project owner; this documentation update did not independently rerun the cloud tests. Keep the backend private.

## Problem statement
Employees need consistent IT troubleshooting and support ticket handling. Manual routing and duplicate requests increase support effort.

## Solution overview
A fictional IT support assistant uses structured LLM intent extraction and LangGraph conditional routing to search knowledge, retrieve tickets and create validated tickets. SQLite persists tickets, conversation checkpoints and approval audit records. Similar unresolved tickets can require human approval.

## Architecture
```mermaid
flowchart TD
 U[Streamlit or CLI] --> I[Initialize request and state]
 I --> D[Decision agent]
 D --> S[Supervisor]
 S -->|Missing fields| C[Clarification response]
 S -->|Knowledge| K[Knowledge search]
 S -->|Lookup| L[Ticket lookup]
 S -->|Creation| T[Ticket creation and duplicate policy]
 S -->|No tool| R[Response]
 K --> R
 L --> R
 T --> R
 C --> F[Finalize and persist state]
 R --> F
 T -. Similar duplicate .-> A[Pending human approval]
 A -. Authorized decision .-> B[Approval execution and audit]
```
The Streamlit client uses FastAPI; the CLI is a separate entry point. The diagram is conceptual, not an exact graph export.

## Technology stack
Python 3.14, LangGraph, LangChain, OpenAI or Google Gemini, FastAPI, Streamlit, SQLite, JSON, pytest and Docker. Optional hybrid retrieval uses sentence-transformers.

## Project structure
`app/` contains application modules; `data/` contains fictional inputs; `scripts/` contains administration utilities; `tests/` contains regression tests; `docs/` contains documentation. `run_api.py`, `run_dashboard.py` and `run_itassist.py` are entry points.

## Dashboard walkthrough

The images below are **illustrative workspace guides**, not live cloud screenshots. Controls may vary by role.

### Workspace and secure sign-in

![Illustrative Workspace and secure sign-in guide](docs/images/slide-3.png)
Enter the provisioned employee ID and your own password.

**Controls and behavior:** Sign in / new session clears browser chat history. Resume requires session ID and token. Refresh reads current state; disconnect clears local attachment; sign out revokes the token.

**Sample action:** EMP1024 (cloud employee; local admin only if provisioned)

**Expected result:** API ready; authenticated session and role shown.

**Important:** Never display passwords or session tokens in a recording.

### Overview

![Illustrative Overview guide](docs/images/slide-4.png)
Understand current session activity at a glance.

**Controls and behavior:** API readiness, pending approvals, browser chat turns and latest request. Values are session-scoped, not company-wide.

**Sample action:** Sign in, ask one knowledge question, then open Overview.

**Expected result:** Ready; latest request completed; chat count reflects browser history.

**Important:** The old Release 2B test count is historical, not a live test run.

### AI Assistant

![Illustrative AI Assistant guide](docs/images/slide-5.png)
Natural-language entry point for all three tools.

**Controls and behavior:** Chat history, Describe your IT issue input and Cancel pending request. Decision extracts intent; supervisor routes; missing details are retained.

**Sample action:** Create a support ticket. → My printer has a paper jam.

**Expected result:** First turn asks for issue; second creates a ticket for the authenticated employee if valid and not duplicate.

**Important:** New session resets browser history; cancellation clears pending work.

### Support Tickets

![Illustrative Support Tickets guide](docs/images/slide-6.png)
Look up a ticket or request creation using forms.

**Controls and behavior:** Enter Ticket ID and click Look up ticket. For creation enter employee ID and issue, then Request ticket creation. Both use agent routing.

**Sample action:** TKTDE000001 (seeded sample); EMP1024 / Printer paper jam

**Expected result:** Existing Outlook ticket details, or a new generated ticket ID.

**Important:** Ticket ownership is enforced; invalid IDs or missing fields are rejected.

### Human Approvals

![Illustrative Human Approvals guide](docs/images/slide-7.png)
Review a potential duplicate before creating another ticket.

**Controls and behavior:** Pending list shows approval ID, existing ticket and expiration. Select approve or reject, confirm review and submit. Support/admin roles only, subject to ownership.

**Sample action:** Create a support ticket for Outlook connection failed

**Expected result:** With seeded Outlook connection failure. ticket, similarity may trigger approval; approve creates a ticket, reject creates none.

**Important:** Use the current pending approval; an expired or resolved request cannot be executed again.

### Knowledge Base

![Illustrative Knowledge Base guide](docs/images/slide-8.png)
Browse published IT articles and test retrieval.

**Controls and behavior:** Filter by title, category or article ID. Expand an article to see content and version. Send to assistant uses normal agent routing.

**Sample action:** How do I reset my VPN password?

**Expected result:** KB001: open VPN portal, select Forgot Password, verify email and follow reset instructions.

**Important:** Use knowledge questions only; this page is not a read-only retrieval sandbox.

### Audit History

![Illustrative Audit History guide](docs/images/slide-9.png)
Inspect recorded approval lifecycle events.

**Controls and behavior:** Enter approval ID and click Load audit. Columns include event ID, event type, previous/new status, actor, reason and event time.

**Sample action:** Use the actual approval ID returned in your demo.

**Expected result:** created: pending / SYSTEM; approved or rejected: EMP1024.

**Important:** Historical reads are owner-scoped; invalid or inaccessible IDs return 404.

### Diagnostics

![Illustrative Diagnostics guide](docs/images/slide-10.png)
Explain how a request was processed.

**Controls and behavior:** Latest request routing JSON, retrieval details when available, article results and execution trace.

**Sample action:** Ask a VPN knowledge question, then open Diagnostics.

**Expected result:** Illustrative route: initialize → decision → supervisor → knowledge search → response → finalize.

**Important:** Actual nodes and timing depend on request; inspect the trace rather than assuming.

### Settings

![Illustrative Settings guide](docs/images/slide-11.png)
Inspect backend configuration and session recovery.

**Controls and behavior:** Read-only settings JSON; environment changes require API restart. Recovery token is hidden unless explicitly revealed.

**Sample action:** Check the active provider and retrieval configuration if exposed.

**Expected result:** OpenAI or Gemini configuration; keyword or hybrid retrieval according to backend settings.

**Important:** Never reveal recovery credentials during evaluation; no API key editing in this page.

### AI Operations Center

![Illustrative AI Operations Center guide](docs/images/slide-12.png)
Administrator-only observability and security analytics.

**Controls and behavior:** Choose 1, 24, 168 or 720 hours. View turns, failed turns, P95 latency, provider usage, agent routing, node latency and RAG retrieval.

**Sample action:** Select 24 hours after running demo requests.

**Expected result:** Inspect live aggregates, security blocks, pre-LLM blocks and recent trace events.

**Important:** Costs are estimates; missing values are unavailable; newest 10,000 events may be shown.

## Fictional test data

| Employee ID | Name | Department |
|---|---|---|
| EMP1024 | John Smith | Engineering |
| EMP1025 | Sarah Johnson | Finance |
| EMP1026 | David Brown | Marketing |

Employee records do not automatically create login credentials. Only EMP1024 is confirmed provisioned in the cloud.

| Ticket ID | Owner | Issue | Category | Priority | Status |
|---|---|---|---|---|---|
| TKTDE000001 | EMP1024 | Outlook connection failure. | Email | Medium | Open |
| TKTDE000002 | EMP1024 | Laptop screen flickering | Hardware | Medium | In Progress |
| TKTDE000003 | EMP1025 | WiFi connectivity issue | Network | Low | Open |

These records are supplied in `data/sample_tickets.json`. Run `python -m scripts.setup_demo` on a local demo installation to insert them. Cloud startup copying the JSON does not establish that the rows were inserted. If a seeded ticket is missing in the cloud, create your own ticket and use its returned ID instead.

## Guided test scenarios

Run these in order using a demo account. Results are expected behavior, not a fresh execution transcript. Use a unique fictional issue if another evaluator has already created the same ticket.

| Test | Screen / input | Expected result |
|---|---|---|
| 01 Login | Sign in with EMP1024 and privately supplied password | Authenticated session |
| 02 Knowledge | AI Assistant: `How do I reset my VPN password?` | KB001 reset instructions |
| 03 Multi-turn | `Create a support ticket` then `My printer has a paper jam.` | Clarification then generated ticket ID, unless duplicate |
| 04 Lookup | `Check ticket <your generated ID>` or Support Tickets lookup | Matching issue, status, priority |
| 05 Exact duplicate | Repeat `Create a support ticket for My printer has a paper jam.` using the exact stored issue text | Existing unresolved ticket; no duplicate insertion |
| 06 Cancellation | Start ticket creation, then use Cancel pending request | Pending request cleared |
| 07 Ownership | As employee EMP1024, look up TKTDE000003 if seeded | Access denied or not found; no other owner's details |
| 08 Invalid ticket | Look up `TKTNOTFOUND` | Safe validation or not-found response |
| 09 Similar issue | With seeded Outlook ticket, ask `Create a support ticket for Outlook connection failed` | Potential approval if similarity policy triggers |
| 10 Approval | Authorized support/admin account reviews a current eligible approval | Reject creates no ticket; approve executes governed action |
| 11 Audit | Load the actual approval ID | Authorized lifecycle events displayed |
| 12 Diagnostics | Ask VPN question and inspect latest trace | Decision, supervisor and knowledge route visible when available |
| 13 Operations | Admin opens AI Operations Center, selects 24 hours | Available telemetry aggregates; no invented metrics |
| 14 Logout | Sign out and sign in again | New authenticated session; old token revoked |
| 15 Persistence | Owner verifies mount, restarts backend during maintenance, signs in and looks up saved ticket | Ticket remains available |

### Example conversation

> **User:** How do I reset my VPN password?  
> **Expected assistant:** KB001 — Open the company VPN portal, select Forgot Password, verify your registered email and follow the reset instructions.

> **User:** Create a support ticket.  
> **Expected assistant:** Requests missing issue information.  
> **User:** My printer has a paper jam.  
> **Expected assistant:** Confirms creation and returns a generated ticket ID if validation and duplicate checks pass.

Use the actual generated ID for lookup. Response wording and similarity decisions can vary. Similarity detection is not guaranteed for every paraphrase; exact duplicate protection is a separate control.

## Setup instructions (Windows PowerShell)
From the project root:
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-api.txt -r requirements-ui.txt
Copy-Item .env.example .env
notepad .env
```
Use your own valid API key. On Linux/macOS use `python3.14 -m venv .venv`, `source .venv/bin/activate` and `cp .env.example .env` instead.

## Environment variables
Set `LLM_PROVIDER` and `ITASSIST_LLM_PROVIDER` consistently to `openai` or `google` (both names are included for compatibility with project revisions). Set `OPENAI_API_KEY` and `OPENAI_MODEL` for OpenAI, or `GOOGLE_API_KEY` and `GOOGLE_MODEL` for Gemini. Use a model available to your account. Default submission uses keyword retrieval; optional hybrid retrieval requires the additional hybrid dependencies and model download. Never commit `.env`.

## Initialize sample data and run
```powershell
python -m scripts.setup_demo
python -m scripts.provision_identity EMP1024 admin
python run_api.py
```
Choose a new password when prompted (12–128 characters). In a second terminal, activate the same environment and run:
```powershell
python -m streamlit run run_dashboard.py
```
Open http://localhost:8501 and sign in as EMP1024 with the password you chose. API documentation: http://localhost:8000/docs. CLI alternative: `python run_itassist.py`.

### Docker alternative
With Docker Compose installed and `.env` configured, run `docker compose up -d --build`. Provision identity with `docker compose exec api python -m scripts.provision_identity EMP1024 admin`. For sample seeding, the existing Dockerfile does not copy sample_tickets.json; copy it first using `docker compose cp data/sample_tickets.json api:/opt/itassist/data/sample_tickets.json`, then run `docker compose exec api python -m scripts.setup_demo`. Open the same dashboard URL. Stop with `docker compose down` (do not use `-v` unless intentionally deleting data).

## Key design decisions
Structured LLM output selects intent and parameters; graph nodes execute Python tools. Required fields, ownership and duplicate policy constrain mutations. SQLite and fictional JSON avoid enterprise dependencies. Human approval and audit support governed actions.

## Testing
`python -m pytest tests -q --tb=short`. Prior development results: 958 passed on Windows and Linux Docker. Historical baseline, not a new run of the current Railway revision.

## Limitations
Local and hosted portfolio demonstration, not production certification. Live LLM calls require internet and valid credentials; model availability and cost depend on provider. Keyword retrieval is the portable default. Native provider tool calling is not asserted: graph-controlled function execution is the documented design. Hosted CI and the latest revision regression results have not been independently verified.
