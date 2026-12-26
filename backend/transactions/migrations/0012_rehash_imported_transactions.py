"""
Move imported transactions to the occurrence-based dedupe hash.

The old hash covered every CSV column, so when SoFi started exporting a
different Type for existing transactions they were imported a second time.
The new hash (banking/handlers/base.py) covers only the date, amount,
description, and an occurrence number.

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
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import migrations
from django.utils import timezone

logger = logging.getLogger(__name__)

BATCH_SIZE = 500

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


def get_identity(transaction, raw, handler_key):
    date, amount, concept = get_imported_fields(transaction, raw, handler_key)
    return date.isoformat(), str(amount), ' '.join(str(concept).split())


def generate_hash(identity, occurrence):
    return hashlib.sha256(json.dumps([*identity, occurrence]).encode()).hexdigest()


def merge_user_edits(original, duplicate, handler_key):
    """Copy edits made only on the duplicate; the original wins conflicts.

    Date, amount and concept count as edited when they differ from the imported
    values, which both rows share because their raw data matches.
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

    imported_values = get_imported_fields(original, load_raw(original), handler_key)
    for field, imported in zip(('date', 'amount', 'concept'), imported_values, strict=True):
        edited = getattr(duplicate, field)
        if getattr(original, field) == imported and edited != imported:
            setattr(original, field, edited)
            changed = True
    return changed


def remove_sofi_duplicates(apps, schema_editor):
    """Remove SoFi re-imports that differ from the original only in Type.

    The running balance must match too, which is what separates a re-import
    from a second identical purchase. Rows without one are left alone.
    """
    Transaction = apps.get_model('transactions', 'Transaction')

    originals = {}
    changed = {}
    duplicate_ids = []
    transactions = (
        Transaction.objects.filter(
            source='import', account__account_type__handler_key__in=SOFI_KEYS
        )
        .select_related('account__account_type')
        .order_by('id')
    )
    for transaction in transactions:
        raw = load_raw(transaction)
        if 'Type' not in raw or raw.get('Current balance', 'nan') == 'nan':
            continue
        del raw['Type']
        key = (transaction.account_id, json.dumps(raw, sort_keys=True))
        original = originals.setdefault(key, transaction)
        if original is transaction:
            continue
        duplicate_ids.append(transaction.id)
        handler_key = transaction.account.account_type.handler_key
        if merge_user_edits(original, transaction, handler_key):
            original.updated_at = timezone.now()
            changed[original.id] = original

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


def rehash_imported_transactions(apps, schema_editor):
    Transaction = apps.get_model('transactions', 'Transaction')

    seen = defaultdict(Counter)
    transactions = list(
        Transaction.objects.filter(source='import')
        .select_related('account__account_type')
        .order_by('id')
    )
    for transaction in transactions:
        handler_key = transaction.account.account_type.handler_key
        identity = get_identity(transaction, load_raw(transaction), handler_key)
        occurrences = seen[transaction.account_id]
        occurrences[identity] += 1
        transaction.dedupe_hash = generate_hash(identity, occurrences[identity])

    # bulk_update leaves updated_at alone: nothing the user sees has changed.
    Transaction.objects.bulk_update(transactions, ['dedupe_hash'], batch_size=BATCH_SIZE)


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
