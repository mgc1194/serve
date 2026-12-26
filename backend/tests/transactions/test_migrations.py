"""
tests/transactions/test_migrations.py — Tests for transactions' data migrations.

The migration functions are called directly with the real models, following
tests/budgets/test_migrations.py.
"""

import importlib
import json
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.apps import apps as real_apps
from django.utils import timezone

from banking.handlers.accounts import ACCOUNT_HANDLERS
from banking.models import AccountType
from tests.factories import AccountFactory, LabelFactory, TransactionFactory
from transactions.models import Transaction
from transactions.utils import upsert_transactions

migration = importlib.import_module('transactions.migrations.0012_rehash_imported_transactions')

SOFI_HEADER = 'Date,Description,Type,Amount,Current balance,Status\n'

# One export per handler that existed at migration 0012, each including an identical pair where possible.
EXPORTS = {
    'sofi-checking': SOFI_HEADER
    + '2026-01-15,COFFEE,Debit Card,-5.00,95.00,Posted\n'
    + '2026-01-15,COFFEE,Debit Card,-5.00,90.00,Posted\n',
    'sofi-savings': SOFI_HEADER + '2026-01-15,INTEREST,Interest,1.10,101.10,Posted\n',
    'co-checking': (
        'Transaction Description,Transaction Date,Transaction Type,Transaction Amount,Balance\n'
        'SHOP,01/15/26,Debit,45.5,10\nPAY,01/15/26,Credit,100,110\n'
    ),
    'co-savings': (
        'Transaction Description,Transaction Date,Transaction Type,Transaction Amount,Balance\n'
        'PAY,01/15/26,Credit,100,110\n'
    ),
    'co-quicksilver': (
        'Transaction Date,Description,Debit,Credit\n'
        '2026-01-15,SHOP,45.5,\n2026-01-15,PAYMENT,,100\n'
    ),
    'amex-delta': 'Date,Description,Amount\n01/15/2026,METRO   FARE,2.45\n',
    'chase': 'Transaction Date,Description,Amount\n01/15/2026,SHOP,-67.89\n',
    'discover': 'Trans. Date,Description,Amount\n01/15/2026,SHOP,29.99\n',
    'wf-checking': 'DATE,DESCRIPTION,AMOUNT\n01/15/2026,SHOP,-10.00\n',
    'wf-savings': 'DATE,DESCRIPTION,AMOUNT\n01/15/2026,INTEREST,0.10\n',
    'citi-costco': (
        'Status,Date,Description,Debit,Credit,Member Name\n'
        'Cleared,01/15/2026,COSTCO,$ 291.80,,\nCleared,01/15/2026,PAYMENT,,-$ 500.00,\n'
    ),
}


def run_migration():
    migration.remove_sofi_duplicates(real_apps, None)
    migration.rehash_imported_transactions(real_apps, None)


def make_account(handler_key):
    return AccountFactory(account_type=AccountType.objects.get(handler_key=handler_key))


def import_csv(account, csv):
    handler = ACCOUNT_HANDLERS[account.account_type.handler_key]
    df = handler.process(BytesIO(csv.encode('latin1')))
    assert df is not None
    return upsert_transactions(df, account)


def make_sofi_row(
    account,
    type_='Direct Deposit',
    balance='1000.0',
    description='PAYROLL',
    days_later=0,
    seconds_later=0,
    **kwargs,
):
    """Create an imported row; the *_later arguments say when it was imported."""
    raw = {
        'Date': '2026-01-15',
        'Description': description,
        'Type': type_,
        'Amount': '500.0',
        'Current balance': balance,
        'Status': 'Posted',
    }
    defaults = {
        'date': '2026-01-15',
        'concept': description,
        'amount': '500.00',
        'raw_data': json.dumps(raw),
        'source': 'import',
        'label': None,
    }
    transaction = TransactionFactory(account=account, **{**defaults, **kwargs})
    # imported_at is auto_now_add, so it can only be set with an update.
    Transaction.objects.filter(id=transaction.id).update(
        imported_at=timezone.now() + timedelta(days=days_later, seconds=seconds_later)
    )
    transaction.refresh_from_db()
    return transaction


@pytest.fixture
def sofi(db):
    return make_account('sofi-checking')


@pytest.mark.django_db
class TestRehashImportedTransactions:
    def test_every_handler_is_covered(self):
        # Accounts added after 0012 have no transactions for it to rehash.
        assert EXPORTS.keys() == ACCOUNT_HANDLERS.keys() - {'fnbo-amtrak'}

    @pytest.mark.parametrize('handler_key', EXPORTS)
    def test_reimporting_after_the_migration_inserts_nothing(self, handler_key):
        account = make_account(handler_key)
        inserted = import_csv(account, EXPORTS[handler_key])['inserted']
        for transaction in Transaction.objects.all():
            transaction.dedupe_hash = f'old-{transaction.id}'
            transaction.save()

        run_migration()

        assert import_csv(account, EXPORTS[handler_key])['inserted'] == 0
        assert Transaction.objects.count() == inserted == EXPORTS[handler_key].count('\n') - 1

    def test_uses_the_imported_values_when_the_transaction_was_edited(self, sofi):
        import_csv(sofi, EXPORTS['sofi-checking'])
        Transaction.objects.update(concept='Morning coffee', amount='-1.00', date='2026-02-01')
        run_migration()
        assert import_csv(sofi, EXPORTS['sofi-checking'])['inserted'] == 0

    def test_handles_the_old_headerless_wells_fargo_layout(self):
        account = make_account('wf-savings')
        raw = {'Date': '01/15/2026', 'Amount': '0.1', '*': '*', '_': 'nan'}
        TransactionFactory(
            account=account,
            source='import',
            raw_data=json.dumps({**raw, 'Description': 'INTEREST'}),
        )
        run_migration()
        assert import_csv(account, EXPORTS['wf-savings'])['inserted'] == 0

    @pytest.mark.parametrize('raw_data', [None, '{}', 'not json', '[]'])
    def test_falls_back_to_stored_fields_without_usable_raw_data(self, raw_data):
        account = make_account('chase')
        TransactionFactory(
            account=account,
            source='import',
            date='2026-01-15',
            concept='SHOP',
            amount='-67.89',
            raw_data=raw_data,
        )
        run_migration()
        assert import_csv(account, EXPORTS['chase'])['inserted'] == 0

    def test_reports_sofi_transactions_that_cannot_be_matched_by_balance(self, sofi, mocker):
        """Without a stored balance, a later export of the same row looks new."""
        mock_logger = mocker.patch.object(migration, 'logger')
        make_sofi_row(sofi, balance='1500.0')
        unmatched = make_sofi_row(sofi, balance='nan')
        run_migration()

        mock_logger.warning.assert_called_once()
        assert f'[{unmatched.id}]' in mock_logger.warning.call_args[0][0]
        csv = SOFI_HEADER + '2026-01-15,PAYROLL,ACH,500.00,1000.00,Posted\n'
        assert import_csv(sofi, csv)['inserted'] == 1

    def test_leaves_manual_transactions_alone(self, sofi):
        manual = TransactionFactory(account=sofi, source='manual')
        run_migration()
        assert Transaction.objects.get(id=manual.id).dedupe_hash == manual.dedupe_hash

    def test_does_not_bump_updated_at(self, sofi):
        transaction = make_sofi_row(sofi)
        run_migration()
        assert Transaction.objects.get(id=transaction.id).updated_at == transaction.updated_at

    def test_is_idempotent(self, sofi):
        make_sofi_row(sofi)
        make_sofi_row(sofi, balance='1500.0')
        run_migration()
        first = list(Transaction.objects.order_by('id').values_list('id', 'dedupe_hash'))
        run_migration()
        assert list(Transaction.objects.order_by('id').values_list('id', 'dedupe_hash')) == first


@pytest.mark.django_db
class TestRemoveSofiDuplicates:
    def test_keeps_only_the_original(self, sofi):
        original = make_sofi_row(sofi)
        make_sofi_row(sofi, type_='ACH', days_later=30)
        run_migration()
        assert list(Transaction.objects.values_list('id', flat=True)) == [original.id]

    def test_keeps_identical_purchases_with_different_balances(self, sofi):
        make_sofi_row(sofi)
        make_sofi_row(sofi, type_='ACH', days_later=30, balance='1500.0')
        run_migration()
        assert Transaction.objects.count() == 2

    def test_keeps_rows_without_a_balance(self, sofi):
        make_sofi_row(sofi, balance='nan')
        make_sofi_row(sofi, type_='ACH', days_later=30, balance='nan')
        run_migration()
        assert Transaction.objects.count() == 2

    @pytest.mark.parametrize(
        ('old', 'new'),
        [
            ('Miscellaneous Debit', 'To House Vault'),
            ('To Checking - 1234', 'To Joint Checking • 1234'),
        ],
    )
    def test_removes_reimports_with_a_reworded_description(self, sofi, old, new):
        original = make_sofi_row(sofi, description=old)
        make_sofi_row(sofi, type_='INTERNAL_TRANSFER', description=new, days_later=30)
        run_migration()

        kept = Transaction.objects.get()
        assert kept.id == original.id
        # The new wording is not a user edit, so it isn't carried over.
        assert kept.concept == old

    def test_matches_same_amount_transfers_by_balance(self, sofi):
        originals = [
            make_sofi_row(sofi, description='Miscellaneous Debit', balance=balance)
            for balance in ('90.0', '80.0', '70.0')
        ]
        for vault, balance in (('House', '90.0'), ('Car', '80.0'), ('Travel', '70.0')):
            make_sofi_row(sofi, description=f'To {vault} Vault', balance=balance, days_later=30)
        run_migration()
        assert set(Transaction.objects.values_list('id', flat=True)) == {o.id for o in originals}

    def test_keeps_transactions_sharing_a_balance_within_one_import(self, sofi):
        """Moving money out, back, and out again returns to the same balance."""
        make_sofi_row(sofi, description='To House Vault')
        make_sofi_row(sofi, description='To Car Vault')
        run_migration()
        assert Transaction.objects.count() == 2

    def test_removes_only_the_reimport_when_transactions_share_a_balance(self, sofi):
        originals = [make_sofi_row(sofi, description=f'Old {n}') for n in range(2)]
        for n in range(2):
            make_sofi_row(sofi, description=f'New {n}', days_later=30)
        run_migration()
        assert set(Transaction.objects.values_list('id', flat=True)) == {o.id for o in originals}

    def test_removes_a_reimport_uploaded_seconds_later(self, sofi):
        original = make_sofi_row(sofi)
        make_sofi_row(sofi, description='REWORDED', seconds_later=10)
        run_migration()
        assert Transaction.objects.get().id == original.id

    def test_leaves_edited_duplicates_for_review_when_the_original_is_ambiguous(self, sofi):
        """The export order may have changed, so the label could belong to either."""
        for description in ('To House Vault', 'To Car Vault'):
            make_sofi_row(sofi, description=description)
        label = LabelFactory(household=sofi.household)
        make_sofi_row(sofi, description='To Joint Car Vault', days_later=30, label=label)
        make_sofi_row(sofi, description='To Joint House Vault', days_later=30)
        run_migration()

        assert Transaction.objects.count() == 4
        assert Transaction.objects.get(label=label).concept == 'To Joint Car Vault'

    def test_edits_on_ambiguous_originals_stay_where_they_are(self, sofi):
        label = LabelFactory(household=sofi.household)
        house = make_sofi_row(sofi, description='To House Vault', label=label)
        car = make_sofi_row(sofi, description='To Car Vault')
        # The later export lists them the other way round.
        make_sofi_row(sofi, description='To Joint Car Vault', days_later=30)
        make_sofi_row(sofi, description='To Joint House Vault', days_later=30)
        run_migration()

        kept = dict(Transaction.objects.values_list('id', 'label_id'))
        assert kept == {house.id: label.id, car.id: None}

    def test_does_not_match_across_accounts(self, sofi):
        make_sofi_row(sofi)
        make_sofi_row(make_account('sofi-savings'), type_='ACH', days_later=30)
        run_migration()
        assert Transaction.objects.count() == 2

    def test_ignores_other_banks(self):
        chase = make_account('chase')
        make_sofi_row(chase)
        make_sofi_row(chase, type_='ACH', days_later=30)
        run_migration()
        assert Transaction.objects.count() == 2

    def test_carries_over_edits_made_only_on_the_duplicate(self, sofi):
        label = LabelFactory(household=sofi.household)
        original = make_sofi_row(sofi)
        make_sofi_row(
            sofi,
            type_='ACH',
            days_later=30,
            label=label,
            additional_labels='work',
            exclude_from_summary=True,
            concept='Salary',
            date='2026-01-16',
            amount='450.00',
        )
        run_migration()

        kept = Transaction.objects.get()
        assert kept.id == original.id
        assert kept.label == label
        assert kept.additional_labels == 'work'
        assert kept.exclude_from_summary is True
        assert kept.concept == 'Salary'
        assert kept.date == date(2026, 1, 16)
        assert kept.amount == Decimal('450.00')
        assert kept.updated_at > original.updated_at

    def test_the_original_wins_conflicting_edits(self, sofi):
        label = LabelFactory(household=sofi.household)
        make_sofi_row(sofi, label=label, concept='Mine', date='2026-01-14', amount='400.00')
        make_sofi_row(
            sofi,
            type_='ACH',
            days_later=30,
            label=LabelFactory(household=sofi.household),
            concept='Other',
            date='2026-01-16',
            amount='450.00',
        )
        run_migration()

        kept = Transaction.objects.get()
        assert kept.label == label
        assert kept.concept == 'Mine'
        assert kept.date == date(2026, 1, 14)
        assert kept.amount == Decimal('400.00')

    def test_keeps_edits_on_the_original_when_the_duplicate_is_untouched(self, sofi):
        original = make_sofi_row(sofi, concept='Mine', date='2026-01-14', amount='400.00')
        make_sofi_row(sofi, type_='ACH', days_later=30)
        run_migration()

        kept = Transaction.objects.get()
        assert (kept.concept, kept.date, kept.amount) == (
            'Mine',
            date(2026, 1, 14),
            Decimal('400.00'),
        )
        assert kept.updated_at == original.updated_at


def test_cannot_be_rolled_back():
    assert not any(operation.reversible for operation in migration.Migration.operations)


@pytest.mark.django_db
def test_sofi_rewording_after_the_migration_does_not_reimport(sofi):
    old = '2026-10-22,To Checking - 1234,WITHDRAWAL,-10.00,500.0,Posted\n'
    new = '2026-10-22,To Joint Checking,INTERNAL_TRANSFER,-10.00,500.00,Posted\n'
    import_csv(sofi, SOFI_HEADER + old)
    run_migration()
    assert import_csv(sofi, SOFI_HEADER + new)['inserted'] == 0


@pytest.mark.django_db
def test_importing_overlapping_date_ranges_adds_only_the_new_days(sofi):
    november = '2026-11-20,COFFEE,Debit Card,-5.00,100.00,Posted\n'
    shared = (
        '2026-12-10,COFFEE,Debit Card,-5.00,95.00,Posted\n'
        '2026-12-10,COFFEE,Debit Card,-5.00,90.00,Posted\n'
    )
    late_december = '2026-12-20,COFFEE,Debit Card,-5.00,85.00,Posted\n'

    assert import_csv(sofi, SOFI_HEADER + november + shared)['inserted'] == 3
    assert import_csv(sofi, SOFI_HEADER + shared + late_december)['inserted'] == 1
    assert Transaction.objects.count() == 4
