from unittest.mock import patch
from app.tools.ticket_creation import create_support_ticket


def test_similarity_duplicate_returns_approval_context():
    ticket = {"ticket_id": "TKT123", "employee_id": "EMP1024"}
    raw = {"created": False, "duplicate": ticket,
           "confirmation_required": True, "similarity_score": 0.95,
           "request_id": "REQ-TEST", "idempotency_replayed": True}
    with patch("app.tools.ticket_creation.get_employee", return_value={"employee_id": "EMP1024"}), patch("app.tools.ticket_creation.create_ticket", return_value=raw):
        result = create_support_ticket("EMP1024", "VPN issue", request_id="REQ-TEST")
    assert result == {"success": False, "created": False,
                      "message": "A potentially matching unresolved ticket exists.",
                      "ticket": ticket, "duplicate_detected": True,
                      "match_type": "similarity", "similarity_score": 0.95,
                      "confirmation_required": True,
                      "error_code": "DUPLICATE_CONFIRMATION_REQUIRED",
                      "request_id": "REQ-TEST", "idempotency_replayed": True}
