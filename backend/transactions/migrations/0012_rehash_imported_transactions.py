"""
Move imported transactions to the occurrence-based dedupe hash.

The old hash covered every CSV column, so when SoFi reworded the Type and
Description of existing transactions they were imported a second time. The new
hash (banking/handlers/base.py) covers only the date, amount, description
(for SoFi, the running balance), and an occurrence number.

SoFi duplicates must be removed before rehashing, or they would be numbered as
genuine repeat purchases. Deliberately irreversible: neither the removed
duplicates nor the old hashes can be restored, and running the old importer
against the new hashes would import every transaction again.

The hash logic is copied here rather than imported so that this migration keeps
producing the same result if the handlers change later.
"""

import hashlib
import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.db import migrations
from django.utils import timezone

logger = logging.getLogger(__name__)

BATCH_SIZE = 500

# Rows of one import are created within milliseconds of each other, while
# uploading another file takes a person longer than this.
IMPORT_GAP = timedelta(seconds=5)

SOFI_KEYS = ('sofi-checking', 'sofi-savings')

DATE_COLUMNS = ('Date', 'Transaction Date', 'Trans. Date', 'DATE')
AMOUNT_COLUMNS = ('Amount', 'AMOUNT')
CONCEPT_COLUMNS = ('Description', 'Transaction Description', 'DESCRIPTION')

DATE_FORMATS = {
    'sofi-savings': '%Y-%m-%d',
    'sofi-checking': '%Y-%m-%d',
    'co-checking': '%m/%d/%y',
    'co-savings': '%m/%d/%y',
    'co-quicksilver': '%Y-%m-%d',
}
DEFAULT_DATE_FORMAT = '%m/%d/%Y'

# Banks whose CSV amounts have the opposite sign to the stored amount.
NEGATED_KEYS = ('amex-delta', 'discover', 'citi-costco')


def load_raw(transaction):
    try:
        raw = json.loads(transaction.raw_data or '{}')
    except ValueError:
        return {}
    return raw if isinstance(raw, dict) else {}


def first_value(raw, columns):
    return next((raw[column] for column in columns if column in raw), None)


def get_imported_fields(transaction, raw, handler_key):
    """Rebuild the (date, amount, description) the handler would produce.

    Reads raw_data because the stored fields can be edited after import, and
    falls back to the stored field when the raw value is missing or unusable.
    """
    try:
        date_format = DATE_FORMATS.get(handler_key, DEFAULT_DATE_FORMAT)
        date = datetime.strptime(first_value(raw, DATE_COLUMNS), date_format).date()
    except (TypeError, ValueError):
        date = transaction.date

    try:
        amount = Decimal(first_value(raw, AMOUNT_COLUMNS))
        if not amount.is_finite():
            raise ValueError('Amount is not a number.')
        if handler_key in NEGATED_KEYS:
            amount = -amount
    except (TypeError, ValueError, InvalidOperation):
        amount = transaction.amount
    amount = amount.quantize(Decimal('0.01')) + 0

    concept = first_value(raw, CONCEPT_COLUMNS)
    if concept is None:
        concept = transaction.concept

    return date, amount, concept


def get_sofi_balance(raw, handler_key):
    if handler_key not in SOFI_KEYS:
        return None
    try:
        balance = Decimal(raw['Current balance'])
    except (KeyError, TypeError, InvalidOperation):
        return None
    return balance.quantize(Decimal('0.01')) + 0 if balance.is_finite() else None


def get_identity(transaction, raw, handler_key):
    date, amount, concept = get_imported_fields(transaction, raw, handler_key)
    balance = get_sofi_balance(raw, handler_key)
    detail = ' '.join(str(concept).split()) if balance is None else f'balance:{balance}'
    return date.isoformat(), str(amount), detail


def generate_hash(identity, occurrence):
    return hashlib.sha256(json.dumps([*identity, occurrence]).encode()).hexdigest()


def merge_user_edits(original, duplicate, handler_key):
    """Copy edits made only on the duplicate; the original wins conflicts.

    Date, amount and concept count as edited when they differ from the values
    that row was imported with.
    """
    changed = False
    if original.label_id is None and duplicate.label_id is not None:
        original.label_id = duplicate.label_id
        changed = True
    if not original.additional_labels and duplicate.additional_labels:
        original.additional_labels = duplicate.additional_labels
        changed = True
    if duplicate.exclude_from_summary and not original.exclude_from_summary:
        original.exclude_from_summary = True
        changed = True

    for field, original_import, duplicate_import in zip(
        ('date', 'amount', 'concept'),
        get_imported_fields(original, load_raw(original), handler_key),
        get_imported_fields(duplicate, load_raw(duplicate), handler_key),
        strict=True,
    ):
        value = getattr(duplicate, field)
        if getattr(original, field) == original_import and value != duplicate_import:
            setattr(original, field, value)
            changed = True
    return changed


def has_user_edits(transaction, handler_key):
    imported = get_imported_fields(transaction, load_raw(transaction), handler_key)
    return bool(
        transaction.label_id is not None
        or transaction.additional_labels
        or transaction.exclude_from_summary
        or (transaction.date, transaction.amount, transaction.concept) != imported
    )


def group_sofi_transactions(Transaction):
    """Group SoFi transactions by account, date, amount and running balance.

    Returns one list per group, holding a list of rows for each import. Rows
    without a balance are left out.
    """
    groups = defaultdict(lambda: defaultdict(list))
    import_numbers = Counter()
    last_imported_at = {}
    transactions = (
        Transaction.objects.filter(
            source='import', account__account_type__handler_key__in=SOFI_KEYS
        )
        .select_related('account__account_type')
        .order_by('id')
    )
    for transaction in transactions:
        account_id = transaction.account_id
        previous = last_imported_at.get(account_id)
        if previous is not None and transaction.imported_at - previous > IMPORT_GAP:
            import_numbers[account_id] += 1
        last_imported_at[account_id] = transaction.imported_at

        raw = load_raw(transaction)
        handler_key = transaction.account.account_type.handler_key
        if get_sofi_balance(raw, handler_key) is not None:
            identity = get_identity(transaction, raw, handler_key)
            groups[account_id, identity][import_numbers[account_id]].append(transaction)
    return [list(imports.values()) for imports in groups.values()]


def remove_sofi_duplicates(apps, schema_editor):
    """Remove SoFi transactions that a later import added a second time.

    SoFi reworded types and descriptions, so re-imports are recognized by date,
    amount and running balance. Transactions within one import can share all
    three (e.g. moving money out, back, and out again), so a group keeps as many
    as its largest import has.

    In such a group there is no telling which original a duplicate belongs to.
    Its duplicates are removed only if none has edits that could be lost or end
    up on the wrong transaction; otherwise the group is left for manual review.
    """
    Transaction = apps.get_model('transactions', 'Transaction')

    changed = {}
    duplicate_ids = []
    skipped_ids = []
    for imports in group_sofi_transactions(Transaction):
        originals = []
        duplicates = []
        for rows in imports:
            duplicates += rows[: len(originals)]
            originals += rows[len(originals) :]

        handler_key = originals[0].account.account_type.handler_key
        if len(originals) == 1:
            original = originals[0]
            for duplicate in duplicates:
                if merge_user_edits(original, duplicate, handler_key):
                    original.updated_at = timezone.now()
                    changed[original.id] = original
        elif any(has_user_edits(duplicate, handler_key) for duplicate in duplicates):
            skipped_ids += [duplicate.id for duplicate in duplicates]
            continue
        duplicate_ids += [duplicate.id for duplicate in duplicates]

    Transaction.objects.bulk_update(
        changed.values(),
        [
            'label',
            'additional_labels',
            'exclude_from_summary',
            'date',
            'amount',
            'concept',
            'updated_at',
        ],
        batch_size=BATCH_SIZE,
    )
    Transaction.objects.filter(id__in=duplicate_ids).delete()
    logger.info(f'Removed {len(duplicate_ids)} duplicated SoFi transactions.')
    if skipped_ids:
        logger.warning(f'Possible SoFi duplicates left for manual review: {skipped_ids}')


def rehash_imported_transactions(apps, schema_editor):
    Transaction = apps.get_model('transactions', 'Transaction')

    seen = defaultdict(Counter)
    without_balance_ids = []
    transactions = list(
        Transaction.objects.filter(source='import')
        .select_related('account__account_type')
        .order_by('id')
    )
    for transaction in transactions:
        handler_key = transaction.account.account_type.handler_key
        raw = load_raw(transaction)
        if handler_key in SOFI_KEYS and get_sofi_balance(raw, handler_key) is None:
            without_balance_ids.append(transaction.id)
        identity = get_identity(transaction, raw, handler_key)
        occurrences = seen[transaction.account_id]
        occurrences[identity] += 1
        transaction.dedupe_hash = generate_hash(identity, occurrences[identity])

    # bulk_update leaves updated_at alone: nothing the user sees has changed.
    Transaction.objects.bulk_update(transactions, ['dedupe_hash'], batch_size=BATCH_SIZE)
    if without_balance_ids:
        # New SoFi imports are matched by balance, which these rows never stored.
        logger.warning(
            'SoFi transactions without a balance, which overlapping imports will add '
            f'again: {without_balance_ids}'
        )


class Migration(migrations.Migration):
    dependencies = [
        ('transactions', '0011_remove_transaction_category'),
        ('banking', '0003_seed_citi_costco'),
    ]

    operations = [
        # No reverse functions, so Django refuses to roll back past this point.
        migrations.RunPython(remove_sofi_duplicates),
        migrations.RunPython(rehash_imported_transactions),
    ]
