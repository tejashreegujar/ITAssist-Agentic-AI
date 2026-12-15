# ITAssist AI — Workspace user guide

Project 3 | Certification demonstration

Based on the project backup `run_dashboard.py` and Package 5 sample data. Examples are expected behavior, not new test results.

## Workspace and secure sign-in

Enter the provisioned employee ID and your own password.

**Controls and behavior:** Sign in / new session clears browser chat history. Resume requires session ID and token. Refresh reads current state; disconnect clears local attachment; sign out revokes the token.

**Sample action:** EMP1024 • admin (demo account)

**Expected result:** API ready; authenticated session and role shown.

**Important:** Never display passwords or session tokens in a recording.

## Overview

Understand current session activity at a glance.

**Controls and behavior:** API readiness, pending approvals, browser chat turns and latest request. Values are session-scoped, not company-wide.

**Sample action:** Sign in, ask one knowledge question, then open Overview.

**Expected result:** Ready; latest request completed; chat count reflects browser history.

**Important:** The old Release 2B test count is historical, not a live test run.

## AI Assistant

Natural-language entry point for all three tools.

**Controls and behavior:** Chat history, Describe your IT issue input and Cancel pending request. Decision extracts intent; supervisor routes; missing details are retained.

**Sample action:** Create a support ticket. → My printer has a paper jam.

**Expected result:** First turn asks for issue; second creates a ticket for the authenticated employee if valid and not duplicate.

**Important:** New session resets browser history; cancellation clears pending work.

## Support Tickets

Look up a ticket or request creation using forms.

**Controls and behavior:** Enter Ticket ID and click Look up ticket. For creation enter employee ID and issue, then Request ticket creation. Both use agent routing.

**Sample action:** TKTDE000001 (seeded sample); EMP1024 / Printer paper jam

**Expected result:** Existing Outlook ticket details, or a new generated ticket ID.

**Important:** Ticket ownership is enforced; invalid IDs or missing fields are rejected.

## Human Approvals

Review a potential duplicate before creating another ticket.

**Controls and behavior:** Pending list shows approval ID, existing ticket and expiration. Select approve or reject, confirm review and submit. Support/admin roles only, subject to ownership.

**Sample action:** Create a support ticket for Outlook connection failed

**Expected result:** With seeded Outlook connection failure. ticket, similarity may trigger approval; approve creates a ticket, reject creates none.

**Important:** Use the current pending approval; an expired or resolved request cannot be executed again.

## Knowledge Base

Browse published IT articles and test retrieval.

**Controls and behavior:** Filter by title, category or article ID. Expand an article to see content and version. Send to assistant uses normal agent routing.

**Sample action:** How do I reset my VPN password?

**Expected result:** KB001: open VPN portal, select Forgot Password, verify email and follow reset instructions.

**Important:** Use knowledge questions only; this page is not a read-only retrieval sandbox.

## Audit History

Inspect recorded approval lifecycle events.

**Controls and behavior:** Enter approval ID and click Load audit. Columns include event ID, event type, previous/new status, actor, reason and event time.

**Sample action:** Use the actual approval ID returned in your demo.

**Expected result:** created: pending / SYSTEM; approved or rejected: EMP1024.

**Important:** Historical reads are owner-scoped; invalid or inaccessible IDs return 404.

## Diagnostics

Explain how a request was processed.

**Controls and behavior:** Latest request routing JSON, retrieval details when available, article results and execution trace.

**Sample action:** Ask a VPN knowledge question, then open Diagnostics.

**Expected result:** Illustrative route: initialize → decision → supervisor → knowledge search → response → finalize.

**Important:** Actual nodes and timing depend on request; inspect the trace rather than assuming.

## Settings

Inspect backend configuration and session recovery.

**Controls and behavior:** Read-only settings JSON; environment changes require API restart. Recovery token is hidden unless explicitly revealed.

**Sample action:** Check the active provider and retrieval configuration if exposed.

**Expected result:** OpenAI or Gemini configuration; keyword or hybrid retrieval according to backend settings.

**Important:** Never reveal recovery credentials during evaluation; no API key editing in this page.

## AI Operations Center

Administrator-only observability and security analytics.

**Controls and behavior:** Choose 1, 24, 168 or 720 hours. View turns, failed turns, P95 latency, provider usage, agent routing, node latency and RAG retrieval.

**Sample action:** Select 24 hours after running demo requests.

**Expected result:** Inspect live aggregates, security blocks, pre-LLM blocks and recent trace events.

**Important:** Costs are estimates; missing values are unavailable; newest 10,000 events may be shown.

## Sample tickets

| ID | Owner | Issue | Status |
|---|---|---|---|
| TKTDE000001 | EMP1024 | Outlook connection failure. | Open |
| TKTDE000002 | EMP1024 | Laptop screen flickering | In Progress |
| TKTDE000003 | EMP1025 | WiFi connectivity issue | Open |

## Demo preparation

Follow the Package 5 README to configure your own API key, initialize sample data and provision EMP1024 as admin with a private password. Start API and dashboard. Demonstrate knowledge search, lookup, multi-turn creation, duplicate prevention, approval, audit and diagnostics. The seed script and clean installation still need verification. The prior 958-test Windows and Linux baseline does not establish that the new submission package works independently.
