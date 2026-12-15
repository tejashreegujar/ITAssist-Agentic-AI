from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.database import db

from app.database.ticket_repository import (
    create_ticket,
    get_employee_tickets
)

from app.tickets.idempotency import (
    IdempotencyConflictError
)


@pytest.fixture
def test_database(tmp_path, monkeypatch):

    database_path = tmp_path / "concurrency.db"

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        database_path
    )

    db.initialize_database()

    return database_path


def count_requests():

    with db.get_connection() as connection:

        return connection.execute(
            "SELECT COUNT(*) FROM idempotency_requests"
        ).fetchone()[0]


# ==============================================
# TEST 1: Concurrent requests with same ID
# ==============================================

def test_concurrent_same_request_id(test_database):

    workers = 10

    barrier = Barrier(workers)

    def worker():

        barrier.wait(timeout=10)

        return create_ticket(
            "EMP1024",
            "VPN connection failure",
            request_id="REQ-CONCURRENT-001"
        )

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    original = [
        result for result in results
        if not result["idempotency_replayed"]
    ]

    replays = [
        result for result in results
        if result["idempotency_replayed"]
    ]

    assert len(original) == 1

    assert len(replays) == 9

    assert all(
        result["created"]
        for result in results
    )

    ticket_ids = {
        result["ticket"]["ticket_id"]
        for result in results
    }

    assert len(ticket_ids) == 1

    assert count_requests() == 1

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


# ==============================================
# TEST 2: Same request ID, different payloads
# ==============================================

def test_concurrent_conflicting_payloads(
    test_database
):

    issues = [
        "VPN connection failure",
        "Laptop keyboard broken"
    ]

    barrier = Barrier(2)

    def worker(issue):

        barrier.wait(timeout=10)

        try:

            result = create_ticket(
                "EMP1024",
                issue,
                request_id="REQ-CONFLICT-001"
            )

            return {
                "conflict": False,
                "result": result
            }

        except IdempotencyConflictError:

            return {
                "conflict": True
            }

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        results = list(
            executor.map(worker, issues)
        )

    assert sum(
        result["conflict"]
        for result in results
    ) == 1

    assert count_requests() == 1

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


# ==============================================
# TEST 3: Different request IDs and employees
# ==============================================

def test_concurrent_unique_request_ids(
    test_database
):

    workers = 5

    barrier = Barrier(workers)

    def worker(index):

        barrier.wait(timeout=10)

        return create_ticket(
            employee_id=f"EMP{1000 + index}",
            issue="VPN connection failure",
            request_id=f"REQ-UNIQUE-{index}"
        )

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(worker, range(workers))
        )

    assert all(
        result["created"]
        for result in results
    )

    assert all(
        not result["idempotency_replayed"]
        for result in results
    )

    ticket_ids = {
        result["ticket"]["ticket_id"]
        for result in results
    }

    assert len(ticket_ids) == 5

    assert count_requests() == 5


# ==============================================
# TEST 4: Different request IDs, same issue
# ==============================================

def test_concurrent_distinct_ids_same_issue(
    test_database
):

    workers = 5

    barrier = Barrier(workers)

    def worker(index):

        barrier.wait(timeout=10)

        return create_ticket(
            "EMP1024",
            "VPN connection failure",
            request_id=f"REQ-DUPLICATE-{index}"
        )

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(worker, range(workers))
        )

    assert sum(
        result["created"]
        for result in results
    ) == 1

    assert all(
        not result["idempotency_replayed"]
        for result in results
    )

    assert count_requests() == 5

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1