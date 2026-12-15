from datetime import datetime, timedelta, timezone

import pytest

from app.database import db

from app.database.approval_repository import (
    ApprovalRepository,
    ApprovalConflictError,
    ApprovalNotFoundError,
    ApprovalOwnershipError
)

from app.approvals import (
    ApprovalAction,
    ApprovalCommand,
    ApprovalLifecycleError,
    ApprovalLifecycleService,
    ApprovalPolicy,
    ApprovalPolicyContext,
    ApprovalRequest,
    ApprovalStatus
)


# ==============================================
# TEST FIXTURES
# ==============================================

@pytest.fixture
def now():

    return datetime(
        2026, 12, 11, 10, 0,
        tzinfo=timezone.utc
    )


@pytest.fixture
def repository(
    tmp_path,
    monkeypatch
):

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        tmp_path / "approval_test.db"
    )

    db.initialize_database()

    return ApprovalRepository()


# ==============================================
# APPROVAL FACTORY
# ==============================================

def make_approval(
    now,
    request_id="REQ-001",
    session_id="SESSION-001",
    employee_id="EMP1024",
    issue="Unable to connect to VPN",
    category="VPN",
    priority="High",
    existing_ticket_id="TKT001",
    similarity_score=0.95
):

    context = ApprovalPolicyContext(
        request_id=request_id,
        employee_id=employee_id,
        issue=issue,
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=similarity_score,
        existing_ticket_id=existing_ticket_id
    )

    policy_result = ApprovalPolicy().evaluate(
        context
    )

    return ApprovalLifecycleService().create_approval(
        context=context,
        policy_result=policy_result,
        session_id=session_id,
        category=category,
        priority=priority,
        now=now
    )


def make_command(
    approval,
    action=ApprovalAction.APPROVE
):

    return ApprovalCommand(
        approval_id=approval.approval_id,
        action=action,
        actor_id="EMP1024",
        reason="Reviewed existing ticket."
    )


def count_records(table):

    allowed_tables = {
        "approval_requests",
        "approval_audit_log"
    }

    assert table in allowed_tables

    with db.get_connection() as connection:

        return connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]


# ==============================================
# TEST 1
# ==============================================

def test_create_approval(
    repository,
    now
):

    approval = make_approval(now)

    saved = repository.create(approval)

    assert saved == approval

    assert saved.status == ApprovalStatus.PENDING

    assert count_records(
        "approval_requests"
    ) == 1


# ==============================================
# TEST 2
# ==============================================

def test_get_by_id(
    repository,
    now
):

    saved = repository.create(
        make_approval(now)
    )

    loaded = repository.get_by_id(
        saved.approval_id,
        saved.session_id
    )

    assert loaded == saved


# ==============================================
# TEST 3
# ==============================================

def test_get_by_request_id(
    repository,
    now
):

    saved = repository.create(
        make_approval(now)
    )

    loaded = repository.get_by_request_id(
        saved.request_id,
        saved.session_id
    )

    assert loaded == saved


# ==============================================
# TEST 4
# ==============================================

def test_unknown_approval_returns_none(
    repository
):

    assert repository.get_by_id(
        "APR-UNKNOWN",
        "SESSION-001"
    ) is None


# ==============================================
# TEST 5
# ==============================================

def test_unknown_request_returns_none(
    repository
):

    assert repository.get_by_request_id(
        "REQ-UNKNOWN",
        "SESSION-001"
    ) is None


# ==============================================
# TEST 6
# ==============================================

def test_creation_audit_event(
    repository,
    now
):

    saved = repository.create(
        make_approval(now)
    )

    events = repository.get_audit_history(
        saved.approval_id,
        saved.session_id
    )

    assert len(events) == 1

    assert events[0]["event_type"] == "created"

    assert events[0]["previous_status"] is None

    assert events[0]["new_status"] == "pending"

    assert events[0]["actor_id"] == "SYSTEM"


# ==============================================
# TEST 7
# ==============================================

def test_idempotent_registration(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    second = repository.create(
        make_approval(now)
    )

    assert first.approval_id == second.approval_id

    assert count_records(
        "approval_requests"
    ) == 1

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 8
# ==============================================

def test_retry_does_not_extend_expiration(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    retry = repository.create(
        make_approval(
            now + timedelta(minutes=10)
        )
    )

    assert retry.expires_at == first.expires_at

    assert retry.created_at == first.created_at


# ==============================================
# TESTS 9-15
# ==============================================

@pytest.mark.parametrize(
    "changes",
    [
        {"issue": "VPN password reset"},
        {"employee_id": "EMP9999"},
        {"session_id": "SESSION-002"},
        {"category": "Network"},
        {"priority": "Critical"},
        {"existing_ticket_id": "TKT999"},
        {"similarity_score": 0.99}
    ]
)
def test_conflicting_payload(
    repository,
    now,
    changes
):

    repository.create(
        make_approval(now)
    )

    with pytest.raises(
        ApprovalConflictError
    ):

        repository.create(
            make_approval(now, **changes)
        )

    assert count_records(
        "approval_requests"
    ) == 1

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 16
# ==============================================

def test_approval_id_collision(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    incoming = make_approval(
        now,
        request_id="REQ-002"
    )

    values = incoming.model_dump()

    values["approval_id"] = first.approval_id

    incoming = ApprovalRequest.model_validate(
        values
    )

    with pytest.raises(
        ApprovalConflictError
    ):

        repository.create(incoming)


# ==============================================
# TEST 17
# ==============================================

def test_distinct_requests(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    second = repository.create(
        make_approval(
            now,
            request_id="REQ-002"
        )
    )

    assert first.approval_id != second.approval_id

    assert count_records(
        "approval_requests"
    ) == 2


# ==============================================
# TEST 18
# ==============================================

def test_session_pending_isolation(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    repository.create(
        make_approval(
            now,
            request_id="REQ-002",
            session_id="SESSION-002"
        )
    )

    pending = repository.list_pending(
        "SESSION-001",
        now=now
    )

    assert pending == [first]


# ==============================================
# TEST 19
# ==============================================

def test_pending_excludes_expired(
    repository,
    now
):

    repository.create(
        make_approval(now)
    )

    pending = repository.list_pending(
        "SESSION-001",
        now=now + timedelta(minutes=30)
    )

    assert pending == []


# ==============================================
# TEST 20
# ==============================================

def test_pending_excludes_approved(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    repository.apply_decision(
        make_command(approval),
        approval.session_id,
        now=now + timedelta(minutes=1)
    )

    assert repository.list_pending(
        approval.session_id,
        now=now + timedelta(minutes=2)
    ) == []


# ==============================================
# TESTS 21-23
# ==============================================

@pytest.mark.parametrize(
    "action, expected",
    [
        (
            ApprovalAction.APPROVE,
            ApprovalStatus.APPROVED
        ),
        (
            ApprovalAction.REJECT,
            ApprovalStatus.REJECTED
        ),
        (
            ApprovalAction.CANCEL,
            ApprovalStatus.CANCELLED
        )
    ]
)
def test_persistent_decision(
    repository,
    now,
    action,
    expected
):

    approval = repository.create(
        make_approval(now)
    )

    result = repository.apply_decision(
        make_command(approval, action),
        approval.session_id,
        now=now + timedelta(minutes=1)
    )

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert result.status == expected

    assert loaded == result

    assert loaded.decided_by == "EMP1024"

    events = repository.get_audit_history(
        approval.approval_id,
        approval.session_id
    )

    assert len(events) == 2

    assert events[1]["previous_status"] == "pending"

    assert events[1]["new_status"] == expected.value


# ==============================================
# TEST 24
# ==============================================

def test_terminal_transition_blocked(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    repository.apply_decision(
        make_command(approval),
        approval.session_id,
        now=now + timedelta(minutes=1)
    )

    with pytest.raises(
        ApprovalLifecycleError
    ):

        repository.apply_decision(
            make_command(
                approval,
                ApprovalAction.REJECT
            ),
            approval.session_id,
            now=now + timedelta(minutes=2)
        )

    assert count_records(
        "approval_audit_log"
    ) == 2


# ==============================================
# TEST 25
# ==============================================

def test_late_decision_expires_approval(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    result = repository.apply_decision(
        make_command(approval),
        approval.session_id,
        now=now + timedelta(minutes=30)
    )

    assert result.status == ApprovalStatus.EXPIRED

    assert result.decided_by == "SYSTEM"

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded == result


# ==============================================
# TEST 26
# ==============================================

def test_expire_pending(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    count = repository.expire_pending(
        now=now + timedelta(minutes=31)
    )

    assert count == 1

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded.status == ApprovalStatus.EXPIRED


# ==============================================
# TEST 27
# ==============================================

def test_expiration_is_idempotent(
    repository,
    now
):

    repository.create(
        make_approval(now)
    )

    current_time = now + timedelta(minutes=31)

    assert repository.expire_pending(
        now=current_time
    ) == 1

    assert repository.expire_pending(
        now=current_time
    ) == 0

    assert count_records(
        "approval_audit_log"
    ) == 2


# ==============================================
# TEST 28
# ==============================================

def test_session_specific_expiration(
    repository,
    now
):

    first = repository.create(
        make_approval(now)
    )

    second = repository.create(
        make_approval(
            now,
            request_id="REQ-002",
            session_id="SESSION-002"
        )
    )

    count = repository.expire_pending(
        session_id="SESSION-001",
        now=now + timedelta(minutes=31)
    )

    assert count == 1

    assert repository.get_by_id(
        first.approval_id,
        first.session_id
    ).status == ApprovalStatus.EXPIRED

    assert repository.get_by_id(
        second.approval_id,
        second.session_id
    ).status == ApprovalStatus.PENDING


# ==============================================
# TEST 29
# ==============================================

def test_expiration_does_not_modify_approved(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    approved = repository.apply_decision(
        make_command(approval),
        approval.session_id,
        now=now + timedelta(minutes=1)
    )

    assert repository.expire_pending(
        now=now + timedelta(hours=2)
    ) == 0

    assert repository.get_by_id(
        approval.approval_id,
        approval.session_id
    ) == approved


# ==============================================
# TESTS 30-33
# ==============================================

@pytest.mark.parametrize(
    "operation",
    [
        "get_by_id",
        "get_by_request_id",
        "apply_decision",
        "get_audit_history"
    ]
)
def test_wrong_session_rejected(
    repository,
    now,
    operation
):

    approval = repository.create(
        make_approval(now)
    )

    wrong_session = "SESSION-WRONG"

    with pytest.raises(
        ApprovalOwnershipError
    ):

        if operation == "get_by_id":

            repository.get_by_id(
                approval.approval_id,
                wrong_session
            )

        elif operation == "get_by_request_id":

            repository.get_by_request_id(
                approval.request_id,
                wrong_session
            )

        elif operation == "apply_decision":

            repository.apply_decision(
                make_command(approval),
                wrong_session,
                now=now
            )

        else:

            repository.get_audit_history(
                approval.approval_id,
                wrong_session
            )

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 34
# ==============================================

def test_unknown_approval_decision(
    repository,
    now
):

    command = ApprovalCommand(
        approval_id="APR-UNKNOWN",
        action=ApprovalAction.APPROVE,
        actor_id="EMP1024"
    )

    with pytest.raises(
        ApprovalNotFoundError
    ):

        repository.apply_decision(
            command,
            "SESSION-001",
            now=now
        )


# ==============================================
# TEST 35
# ==============================================

def test_creation_audit_failure_rolls_back(
    repository,
    now,
    monkeypatch
):

    def fail_audit(*args, **kwargs):

        raise RuntimeError(
            "Simulated audit failure."
        )

    monkeypatch.setattr(
        repository,
        "_insert_audit_event",
        fail_audit
    )

    with pytest.raises(RuntimeError):

        repository.create(
            make_approval(now)
        )

    assert count_records(
        "approval_requests"
    ) == 0

    assert count_records(
        "approval_audit_log"
    ) == 0


# ==============================================
# TEST 36
# ==============================================

def test_decision_audit_failure_rolls_back(
    repository,
    now,
    monkeypatch
):

    approval = repository.create(
        make_approval(now)
    )

    def fail_audit(*args, **kwargs):

        raise RuntimeError(
            "Simulated audit failure."
        )

    monkeypatch.setattr(
        repository,
        "_insert_audit_event",
        fail_audit
    )

    with pytest.raises(RuntimeError):

        repository.apply_decision(
            make_command(approval),
            approval.session_id,
            now=now + timedelta(minutes=1)
        )

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded.status == ApprovalStatus.PENDING

    assert loaded.decided_at is None

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 37
# ==============================================

def test_persistence_across_repository_instances(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    db.initialize_database()

    new_repository = ApprovalRepository()

    loaded = new_repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded == approval


# ==============================================
# TEST 38
# ==============================================

def test_registration_replay_after_approval(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    approved = repository.apply_decision(
        make_command(approval),
        approval.session_id,
        now=now + timedelta(minutes=1)
    )

    replay = repository.create(
        make_approval(
            now + timedelta(minutes=2)
        )
    )

    assert replay == approved

    assert count_records(
        "approval_requests"
    ) == 1

    assert count_records(
        "approval_audit_log"
    ) == 2


# ==============================================
# TEST 39
# ==============================================

def test_terminal_registration_rejected(
    repository,
    now
):

    approval = make_approval(now)

    approved = (
        ApprovalLifecycleService().apply_decision(
            approval,
            make_command(approval),
            now=now + timedelta(minutes=1)
        )
    )

    with pytest.raises(
        ApprovalConflictError
    ):

        repository.create(approved)

    assert count_records(
        "approval_requests"
    ) == 0


# ==============================================
# TEST 40
# ==============================================

def test_utc_timestamp_normalization(
    repository,
    now
):

    offset_timezone = timezone(
        timedelta(hours=5, minutes=30)
    )

    approval = make_approval(
        now.astimezone(offset_timezone)
    )

    repository.create(approval)

    with db.get_connection() as connection:

        row = connection.execute(
            """
            SELECT created_at, expires_at
            FROM approval_requests
            WHERE approval_id = ?
            """,
            (approval.approval_id,)
        ).fetchone()

    assert row["created_at"].endswith("+00:00")

    assert row["expires_at"].endswith("+00:00")