# ITAssist-Agentic-AI

Project 3 — AI Operations Assistant Using Agentic AI

## Problem statement
Employees need consistent IT troubleshooting and support ticket handling. Manual routing and duplicate requests increase support effort.

## Solution overview
A local fictional IT support assistant uses structured LLM intent extraction and LangGraph conditional routing to search knowledge, retrieve tickets and create validated tickets. SQLite persists tickets, conversation checkpoints and approval audit records. Similar unresolved tickets can require human approval.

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

## Setup instructions (Windows PowerShell)
From the project root:
```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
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

## Sample inputs and expected outputs
| Input | Expected output |
|---|---|
| How do I reset my VPN password? | KB001 password reset instructions |
| Check ticket TKTDE000001 | Outlook connection failure, Email, Medium, Open |
| Create a support ticket | Request for missing issue description |
| My printer is jammed (after the previous prompt) | New ticket ID and confirmation, subject to validation |
| Create a support ticket for Outlook connection failure. | Existing unresolved ticket; no duplicate insertion |
| Create a support ticket for Outlook connection failed | Potential duplicate requiring approval |

These are expected demo outcomes, not a new execution transcript.

## Key design decisions
Structured LLM output selects intent and parameters; graph nodes execute Python tools. Required fields, ownership and duplicate policy constrain mutations. SQLite and fictional JSON avoid enterprise dependencies. Human approval and audit support governed actions.

## Testing
`python -m pytest tests -q --tb=short`. Prior development results: 958 passed on Windows and Linux Docker. This submission overlay has not been independently regression-tested.

## Limitations
Local demonstration, not production certification. Live LLM calls require internet and valid credentials; model availability and cost depend on provider. Keyword retrieval is the portable default. Native provider tool calling is not asserted: graph-controlled function execution is the documented design. Hosted CI and fresh installation of this overlay remain to be verified.

## Prerequisites

- Python 3.14.3 (64-bit recommended)
- Python pip and virtual environment support
- A valid OpenAI or Google Gemini API key
- Internet connectivity for dependency installation and LLM requests
- Windows PowerShell for the commands shown below

## Dependency Installation

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

Install the verified application dependencies:

```powershell
python -m pip install -r requirements.txt -c requirements-lock.txt
```

Alternatively, standard dependency installation is supported:

```powershell
python -m pip install -r requirements.txt
```

Validate dependency consistency:

```powershell
python -m pip check
```

The `requirements-lock.txt` file contains 89 pinned dependencies captured from the successfully tested Windows evaluator environment.

The default installation uses lightweight knowledge retrieval without requiring PyTorch or sentence-transformers.

Optional Hybrid RAG dependencies are available separately in `requirements-hybrid.txt`.

## Environment Configuration

Create a local environment configuration file:

```powershell
Copy-Item .env.example .env
```

Configure the selected LLM provider and its valid API key in `.env`.

Never commit actual API keys or the `.env` file to source control.

## Automated Testing

Run the complete regression suite:

```powershell
python -m pytest tests -q --tb=short --import-mode=importlib
```

### Verified Test Results

| Environment | Passed | Failed |
|---|---:|---:|
| Windows development environment | 958 | 0 |
| Linux Docker environment | 958 | 0 |
| Fresh Windows evaluator — Run 1 | 958 | 0 |
| Fresh Windows evaluator — Run 2 | 958 | 0 |

The fresh evaluator environment was independently installed using Python 3.14.3.

Both regression runs completed successfully in 90.82 seconds and 74.47 seconds respectively.

Dependency consistency checks reported no broken requirements.

## Reproducibility

The project includes:

- Complete application source code
- Pinned dependency versions
- Environment configuration template
- Sample employee, knowledge base and ticket data
- Automated regression tests
- Architecture and deployment documentation
- Docker configuration
- Workspace user guide and demonstration presentation

The default lightweight Windows evaluator configuration has been validated independently. Optional Hybrid RAG dependencies are not included in the Windows dependency lock file.

Live LLM functionality requires a valid API key and access to the configured model.