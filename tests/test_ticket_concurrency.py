from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.database import db

from app.database.ticket_repository import (
    create_ticket,
    get_employee_tickets
)


@pytest.fixture
def test_database(tmp_path, monkeypatch):

    database_path = (
        tmp_path / "concurrency_tickets.db"
    )

    monkeypatch.setattr(
        db,
        "DATABASE_PATH",
        database_path
    )

    db.initialize_database()

    return database_path


def test_concurrent_exact_duplicates(
    test_database
):

    worker_count = 10

    barrier = Barrier(worker_count)

    def worker():

        barrier.wait(timeout=10)

        return create_ticket(
            employee_id="EMP1024",
            issue="VPN connection failure",
            category="VPN",
            priority="High"
        )

    with ThreadPoolExecutor(
        max_workers=worker_count
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(worker_count)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    created = [
        result
        for result in results
        if result["created"]
    ]

    duplicates = [
        result
        for result in results
        if not result["created"]
    ]

    assert len(created) == 1

    assert len(duplicates) == 9

    ticket_id = created[0]["ticket"]["ticket_id"]

    assert all(
        result["duplicate"]["ticket_id"] == ticket_id
        for result in duplicates
    )

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_concurrent_similarity_duplicates(
    test_database
):

    issues = [
        "VPN connection failure",
        "Unable to connect to VPN",
        "Cannot connect to VPN",
        "VPN is not connecting"
    ]

    barrier = Barrier(len(issues))

    def worker(issue):

        barrier.wait(timeout=10)

        return create_ticket(
            employee_id="EMP1024",
            issue=issue,
            category="VPN",
            priority="High"
        )

    with ThreadPoolExecutor(
        max_workers=len(issues)
    ) as executor:

        results = list(
            executor.map(worker, issues)
        )

    created = [
        result
        for result in results
        if result["created"]
    ]

    duplicates = [
        result
        for result in results
        if not result["created"]
    ]

    assert len(created) == 1

    assert len(duplicates) == 3

    assert all(
        result["confirmation_required"]
        for result in duplicates
    )

    assert len(
        get_employee_tickets("EMP1024")
    ) == 1


def test_concurrent_different_employees(
    test_database
):

    employees = [
        "EMP1001",
        "EMP1002",
        "EMP1003",
        "EMP1004",
        "EMP1005"
    ]

    barrier = Barrier(len(employees))

    def worker(employee_id):

        barrier.wait(timeout=10)

        return create_ticket(
            employee_id=employee_id,
            issue="VPN connection failure"
        )

    with ThreadPoolExecutor(
        max_workers=len(employees)
    ) as executor:

        results = list(
            executor.map(worker, employees)
        )

    assert all(
        result["created"]
        for result in results
    )

    ticket_ids = {
        result["ticket"]["ticket_id"]
        for result in results
    }

    assert len(ticket_ids) == 5


def test_concurrent_different_issues(
    test_database
):

    issues = [
        "VPN connection failure",
        "VPN password reset",
        "Laptop keyboard is broken",
        "Outlook not sending email"
    ]

    barrier = Barrier(len(issues))

    def worker(issue):

        barrier.wait(timeout=10)

        return create_ticket(
            employee_id="EMP1024",
            issue=issue
        )

    with ThreadPoolExecutor(
        max_workers=len(issues)
    ) as executor:

        results = list(
            executor.map(worker, issues)
        )

    assert all(
        result["created"]
        for result in results
    )

    assert len(
        get_employee_tickets("EMP1024")
    ) == 4