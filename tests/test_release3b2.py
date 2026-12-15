
import pytest

from app.config import (
    get_approval_expiration_minutes
)

from app.approvals.lifecycle import (
    ApprovalLifecycleService
)

from app.tickets.approval_service import (
    TicketApprovalService
)


ENV_KEY = "ITASSIST_APPROVAL_EXPIRATION_MINUTES"


def test_default_expiration(monkeypatch):

    monkeypatch.delenv(ENV_KEY, raising=False)

    assert get_approval_expiration_minutes() == 30


@pytest.mark.parametrize(
    "value,expected",
    [
        ("1", 1),
        ("5", 5),
        ("30", 30),
        ("60", 60),
        ("1440", 1440)
    ]
)
def test_valid_expiration(
    monkeypatch,
    value,
    expected
):

    monkeypatch.setenv(ENV_KEY, value)

    assert (
        get_approval_expiration_minutes()
        == expected
    )


@pytest.mark.parametrize(
    "value",
    [
        "0",
        "-1",
        "1441",
        "abc",
        "",
        "1.5",
        "true",
        "None"
    ]
)
def test_invalid_expiration(
    monkeypatch,
    value
):

    monkeypatch.setenv(ENV_KEY, value)

    with pytest.raises(ValueError):
        get_approval_expiration_minutes()


def test_default_lifecycle_configuration(monkeypatch):

    monkeypatch.delenv(ENV_KEY, raising=False)

    service = TicketApprovalService(
        repository=object(),
        policy=object()
    )

    assert service._lifecycle.expiration_minutes == 30


def test_configured_lifecycle(monkeypatch):

    monkeypatch.setenv(ENV_KEY, "1")

    service = TicketApprovalService(
        repository=object(),
        policy=object()
    )

    assert service._lifecycle.expiration_minutes == 1


def test_injected_lifecycle_takes_precedence(monkeypatch):

    monkeypatch.setenv(ENV_KEY, "1")

    lifecycle = ApprovalLifecycleService(
        expiration_minutes=15
    )

    service = TicketApprovalService(
        repository=object(),
        policy=object(),
        lifecycle=lifecycle
    )

    assert service._lifecycle is lifecycle

    assert service._lifecycle.expiration_minutes == 15


def test_invalid_configuration_blocks_initialization(
    monkeypatch
):

    monkeypatch.setenv(ENV_KEY, "invalid")

    with pytest.raises(ValueError):

        TicketApprovalService(
            repository=object(),
            policy=object()
        )
