from concurrent.futures import ThreadPoolExecutor

from datetime import datetime, timedelta, timezone

from threading import Barrier

import pytest

from app.database import db

from app.database.approval_repository import (
    ApprovalRepository,
    ApprovalConflictError
)

from app.approvals import (
    ApprovalAction,
    ApprovalCommand,
    ApprovalLifecycleError,
    ApprovalLifecycleService,
    ApprovalPolicy,
    ApprovalPolicyContext,
    ApprovalStatus
)


# ==============================================
# FIXTURES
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
        tmp_path / "approval_concurrency.db"
    )

    db.initialize_database()

    return ApprovalRepository()


# ==============================================
# HELPERS
# ==============================================

def make_approval(
    now,
    request_id="REQ-001",
    issue="Unable to connect to VPN"
):

    context = ApprovalPolicyContext(
        request_id=request_id,
        employee_id="EMP1024",
        issue=issue,
        duplicate_detected=True,
        match_type="similarity",
        similarity_score=0.95,
        existing_ticket_id="TKT001"
    )

    return ApprovalLifecycleService().create_approval(
        context=context,
        policy_result=ApprovalPolicy().evaluate(
            context
        ),
        session_id="SESSION-001",
        category="VPN",
        priority="High",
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
        reason="Concurrent approval test."
    )


def count_records(table):

    assert table in {
        "approval_requests",
        "approval_audit_log"
    }

    with db.get_connection() as connection:

        return connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]


# ==============================================
# TEST 1
# CONCURRENT REGISTRATION
# ==============================================

def test_concurrent_same_request_registration(
    repository,
    now
):

    workers = 10

    barrier = Barrier(
        workers,
        timeout=10
    )

    def execute(index):

        approval = make_approval(now)

        barrier.wait()

        return repository.create(
            approval
        )

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(
                execute,
                range(workers)
            )
        )

    approval_ids = {
        result.approval_id
        for result in results
    }

    assert len(approval_ids) == 1

    assert count_records(
        "approval_requests"
    ) == 1

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 2
# CONFLICTING REGISTRATION
# ==============================================

def test_concurrent_conflicting_payloads(
    repository,
    now
):

    barrier = Barrier(
        2,
        timeout=10
    )

    def execute(issue):

        approval = make_approval(
            now,
            issue=issue
        )

        barrier.wait()

        try:

            repository.create(approval)

            return "created"

        except ApprovalConflictError:

            return "conflict"

    issues = [
        "Unable to connect to VPN",
        "VPN password reset"
    ]

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        results = list(
            executor.map(
                execute,
                issues
            )
        )

    assert results.count("created") == 1

    assert results.count("conflict") == 1

    assert count_records(
        "approval_requests"
    ) == 1

    assert count_records(
        "approval_audit_log"
    ) == 1


# ==============================================
# TEST 3
# CONCURRENT DISTINCT REQUESTS
# ==============================================

def test_concurrent_distinct_requests(
    repository,
    now
):

    workers = 5

    barrier = Barrier(
        workers,
        timeout=10
    )

    def execute(index):

        approval = make_approval(
            now,
            request_id=f"REQ-{index}"
        )

        barrier.wait()

        return repository.create(
            approval
        )

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(
                execute,
                range(workers)
            )
        )

    assert len({
        result.approval_id
        for result in results
    }) == workers

    assert count_records(
        "approval_requests"
    ) == workers

    assert count_records(
        "approval_audit_log"
    ) == workers


# ==============================================
# TEST 4
# CONCURRENT APPROVE AND REJECT
# ==============================================

def test_concurrent_conflicting_decisions(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    barrier = Barrier(
        2,
        timeout=10
    )

    def execute(action):

        barrier.wait()

        try:

            result = repository.apply_decision(
                make_command(
                    approval,
                    action
                ),
                approval.session_id,
                now=now + timedelta(minutes=1)
            )

            return result.status.value

        except ApprovalLifecycleError:

            return "blocked"

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        results = list(
            executor.map(
                execute,
                [
                    ApprovalAction.APPROVE,
                    ApprovalAction.REJECT
                ]
            )
        )

    assert results.count("blocked") == 1

    assert (
        results.count("approved")
        + results.count("rejected")
    ) == 1

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded.status.value in results

    assert count_records(
        "approval_audit_log"
    ) == 2


# ==============================================
# TEST 5
# CONCURRENT IDENTICAL DECISIONS
# ==============================================

def test_concurrent_same_decision(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    workers = 5

    barrier = Barrier(
        workers,
        timeout=10
    )

    def execute(index):

        barrier.wait()

        try:

            result = repository.apply_decision(
                make_command(approval),
                approval.session_id,
                now=now + timedelta(minutes=1)
            )

            return result.status.value

        except ApprovalLifecycleError:

            return "blocked"

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(
                execute,
                range(workers)
            )
        )

    assert results.count("approved") == 1

    assert results.count("blocked") == 4

    assert count_records(
        "approval_audit_log"
    ) == 2


# ==============================================
# TEST 6
# CONCURRENT EXPIRATION AND APPROVAL
# ==============================================

def test_concurrent_expiration_and_decision(
    repository,
    now
):

    approval = repository.create(
        make_approval(now)
    )

    deadline = now + timedelta(minutes=30)

    barrier = Barrier(
        2,
        timeout=10
    )

    def expire():

        barrier.wait()

        return repository.expire_pending(
            now=deadline
        )

    def approve():

        barrier.wait()

        try:

            result = repository.apply_decision(
                make_command(approval),
                approval.session_id,
                now=deadline
            )

            return result.status.value

        except ApprovalLifecycleError:

            return "blocked"

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        expire_future = executor.submit(
            expire
        )

        approve_future = executor.submit(
            approve
        )

        expired_count = expire_future.result(
            timeout=20
        )

        decision_result = approve_future.result(
            timeout=20
        )

    assert expired_count in {0, 1}

    assert decision_result in {
        "expired",
        "blocked"
    }

    loaded = repository.get_by_id(
        approval.approval_id,
        approval.session_id
    )

    assert loaded.status == ApprovalStatus.EXPIRED

    assert count_records(
        "approval_audit_log"
    ) == 2