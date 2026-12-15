# Release 3D security acceptance

Scope: single-process local portfolio deployment. This is not an independent penetration test or production certification.

Verified user regression after Package 2: 945 passed, 13 dependency deprecation warnings, zero failures. Package 3 adds four HTTP acceptance tests with real SQLite session storage and mocked graph execution. Record actual results before signing off.

| Control | Evidence |
|---|---|
| Identity and role checks | test_release3d_batch33a.py |
| Approval ownership | test_release3d_batch33b2.py; test_release3d_final_isolation.py |
| Repository scope and cross-session reads | test_release3d_final_isolation.py |
| Request limits, expiry, revocation | test_release3d_final_api_security.py |
| Cross-session writes, logout, approval and analytics denial | test_release3d_security_acceptance.py |

Release gate: all targeted tests and full regression pass; no unresolved critical findings; local deployment only. Preserve strict employee ownership for all roles; trusted local CLI is a separate execution boundary. Process-local global rate limiting is not distributed or per-user protection. Public deployment requires TLS, stronger admission controls, secret management and independent security review. Live provider and container validation remain separate release gates.
