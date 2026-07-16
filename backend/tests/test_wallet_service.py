"""
Tests for the wallet balance state machine - see
app/modules/wallet/service.py.

Uses a minimal fake SQLAlchemy `Session` stand-in (add/commit/refresh are
no-ops) so these tests exercise only the balance-mutation business logic,
not a real database - real DB behavior (constraints, uniqueness, etc.) is
covered by manual/integration testing against the actual Postgres
container instead.
"""

import uuid
from decimal import Decimal

import pytest

from app.modules.wallet.models import Wallet, WalletTransactionStatus
from app.modules.wallet.service import (
    InsufficientBalanceError,
    TransactionAlreadyResolvedError,
    resolve_transaction,
    start_deposit,
    start_withdraw,
)


class FakeSession:
    """Stands in for a SQLAlchemy Session - only add/commit/refresh are used by service.py."""

    def add(self, obj: object) -> None:
        pass

    def commit(self) -> None:
        pass

    def refresh(self, obj: object) -> None:
        pass


@pytest.fixture()
def db() -> FakeSession:
    return FakeSession()


@pytest.fixture()
def wallet() -> Wallet:
    return Wallet(id=uuid.uuid4(), user_id=uuid.uuid4(), balance=Decimal("0"))


def test_deposit_does_not_credit_balance_until_success(db: FakeSession, wallet: Wallet) -> None:
    txn = start_deposit(db, wallet, Decimal("1000"))
    assert wallet.balance == Decimal("0")
    assert txn.status == WalletTransactionStatus.pending

    resolve_transaction(db, wallet, txn, WalletTransactionStatus.success)
    assert wallet.balance == Decimal("1000")


def test_failed_deposit_never_credits_balance(db: FakeSession, wallet: Wallet) -> None:
    txn = start_deposit(db, wallet, Decimal("1000"))
    resolve_transaction(db, wallet, txn, WalletTransactionStatus.failed)
    assert wallet.balance == Decimal("0")


def test_withdraw_reserves_balance_immediately(db: FakeSession, wallet: Wallet) -> None:
    wallet.balance = Decimal("5000")
    withdrawal = start_withdraw(db, wallet, Decimal("2000"))
    assert wallet.balance == Decimal("3000")
    assert withdrawal.status == WalletTransactionStatus.pending


def test_withdraw_rejects_amount_over_balance(db: FakeSession, wallet: Wallet) -> None:
    wallet.balance = Decimal("100")
    with pytest.raises(InsufficientBalanceError):
        start_withdraw(db, wallet, Decimal("500"))


def test_failed_withdraw_refunds_reserved_amount(db: FakeSession, wallet: Wallet) -> None:
    wallet.balance = Decimal("5000")
    withdrawal = start_withdraw(db, wallet, Decimal("2000"))
    assert wallet.balance == Decimal("3000")

    resolve_transaction(db, wallet, withdrawal, WalletTransactionStatus.failed)
    assert wallet.balance == Decimal("5000")


def test_successful_withdraw_needs_no_further_balance_change(db: FakeSession, wallet: Wallet) -> None:
    wallet.balance = Decimal("5000")
    withdrawal = start_withdraw(db, wallet, Decimal("2000"))

    resolve_transaction(db, wallet, withdrawal, WalletTransactionStatus.success)
    assert wallet.balance == Decimal("3000")


def test_cannot_resolve_a_transaction_twice(db: FakeSession, wallet: Wallet) -> None:
    txn = start_deposit(db, wallet, Decimal("1000"))
    resolve_transaction(db, wallet, txn, WalletTransactionStatus.success)

    with pytest.raises(TransactionAlreadyResolvedError):
        resolve_transaction(db, wallet, txn, WalletTransactionStatus.success)
