"""
tests/banking/test_fnbo_amtrak.py — FNBO Amtrak Card, from seeded type to import.
"""

from io import BytesIO

import pytest

from banking.models import AccountType
from tests.factories import AccountFactory
from transactions.models import Transaction
from transactions.utils import upsert_transactions

COFFEE = b'2026-01-15,-5.00,CORNER CAFE          Springfield  VA USA\n'
LUNCH = b'2026-01-16,-9.50,LUNCH PLACE          Springfield  VA USA\n'


@pytest.mark.django_db
def test_seeded_account_imports_repeat_purchases_once_each():
    account_type = AccountType.objects.get(handler_key='fnbo-amtrak')
    assert str(account_type) == 'First National Bank of Omaha (FNBO) — Amtrak Card'
    account = AccountFactory(account_type=account_type)
    handler = account_type.get_handler()

    first = upsert_transactions(handler.process(BytesIO(COFFEE + COFFEE)), account)
    second = upsert_transactions(handler.process(BytesIO(COFFEE + COFFEE + LUNCH)), account)

    assert (first['inserted'], second['inserted'], second['skipped']) == (2, 1, 2)
    assert Transaction.objects.count() == 3
