"""
api/v1/summary.py — Transaction summary endpoints.

Endpoints:
    GET /api/v1/summary/      — returns transactions aggregated by label (and
                                category if assigned) for a given household
                                and optional month.
    GET /api/v1/summary/year/ — the same aggregation for a calendar year,
                                broken down by month.

Query parameters:
    household_id (int, required)  — household to summarise
    month        (str, optional)  — /summary/ only. ISO month string "YYYY-MM";
                                    when omitted all-time totals are returned.
    year         (int, required)  — /summary/year/ only. Calendar year.
"""

import logging
from collections import defaultdict
from datetime import MAXYEAR, MINYEAR, datetime
from decimal import Decimal

from django.db.models import Count, Min, Sum
from django.db.models.functions import ExtractMonth
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError
from ninja.security import django_auth

from budgets.models import Category
from schemas.summary import (
    CategorySummarySchema,
    LabelSummarySchema,
    SummarySchema,
    YearCategorySummarySchema,
    YearLabelSummarySchema,
    YearSectionSchema,
    YearSummarySchema,
)
from transactions.models import Transaction
from users.models import Household

logger = logging.getLogger(__name__)

router = Router(tags=['Summary'], auth=django_auth)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _household_transactions(request, household_id: int):
    """Returns the household's transactions, or raises 404/403.

    Raises:
        HttpError: 403 if the requesting user is not a member of the household.
        HttpError: 404 if the household does not exist.
    """
    household = get_object_or_404(Household, pk=household_id)
    if not household.users.filter(pk=request.user.pk).exists():
        raise HttpError(403, 'You are not a member of this household.')
    return Transaction.objects.filter(account__household_id=household_id)


def _earliest_transaction_date(transactions) -> str | None:
    """ISO date of the oldest transaction in the queryset, or None if empty."""
    earliest = transactions.aggregate(earliest=Min('date'))['earliest']
    return earliest.isoformat() if earliest else None


def _is_earning(category_type: str | None, total: Decimal | float) -> bool:
    """Category type decides the section; without one, the total's sign does."""
    if category_type is not None:
        return category_type == Category.Type.EARNING
    return total >= 0


def _build_category_rows(
    label_rows: list[LabelSummarySchema],
) -> list[CategorySummarySchema]:
    """Groups LabelSummarySchema rows into CategorySummarySchema rows.

    Labels without a category land in a bucket keyed by category_id=None.
    Categories are sorted alphabetically by name; uncategorised lands last.
    Within each category labels are sorted alphabetically by name.
    """
    buckets: dict[int | None, list[LabelSummarySchema]] = defaultdict(list)
    names: dict[int | None, str] = {}
    for row in label_rows:
        buckets[row.category_id].append(row)
        names[row.category_id] = row.category_name

    result: list[CategorySummarySchema] = []
    # Sort: named categories first (alphabetically), then uncategorised
    for category_id in sorted(buckets, key=lambda cid: (names[cid] == '', names[cid])):
        labels = sorted(buckets[category_id], key=lambda r: r.label_name)
        total = sum(r.total for r in labels)
        result.append(
            CategorySummarySchema(
                category_id=category_id,
                category_name=names[category_id],
                total=float(total),
                labels=labels,
            )
        )
    return result


# ── GET /summary/ ─────────────────────────────────────────────────────────────


@router.get('/summary/', response=SummarySchema)
def get_summary(
    request,
    household_id: int,
    month: str | None = None,
):
    """Returns transactions aggregated by label for a household.

    Transactions are split into earnings and spending sections by the label's
    assigned category type (Category.Type.EARNING / SPENDING) — a category
    marked "spending" always surfaces under Spending, even for a label whose
    own net total happens to be positive (e.g. a refund or deposit filed
    under an otherwise-spending category). A label with no category falls
    back to splitting by the sign of its net total (positive -> earnings,
    negative -> spending), since there's no category type to defer to.
    Labels with no category appear at the bottom of their section under a
    category_id=None key. Transactions that have no label at all are counted
    separately in ``uncategorised_total`` and are not included in either
    section.

    The response always includes ``earliest_transaction_date`` — the ISO date
    of the oldest transaction in the household (regardless of the month filter),
    or None when no transactions exist.  The frontend uses this to bound the
    year/month pickers so users cannot select periods with no data.

    Args:
        request:      The HTTP request object. Must be authenticated.
        household_id: The household whose transactions to summarise.
        month:        Optional ISO month string "YYYY-MM".  When provided only
                      transactions whose ``date`` falls within that calendar
                      month are included.

    Returns:
        SummarySchema with earnings, spending, total, balance,
        uncategorised_total, and earliest_transaction_date.

    Raises:
        HttpError: 400 if ``month`` is provided but is not a valid "YYYY-MM"
                   string.
        HttpError: 403 if the requesting user is not a member of the household.
        HttpError: 404 if the household does not exist.
    """
    all_qs = _household_transactions(request, household_id)

    # ── Parse month filter ────────────────────────────────────────────────────
    year: int | None = None
    month_num: int | None = None

    if month is not None:
        try:
            parsed = datetime.strptime(month, '%Y-%m')
            year, month_num = parsed.year, parsed.month
        except ValueError:
            raise HttpError(400, 'month must be a valid "YYYY-MM" string.') from None

    # ── Earliest transaction date (unfiltered — always household-wide) ────────
    earliest_transaction_date = _earliest_transaction_date(all_qs)

    # ── Base queryset scoped to household (+ optional month filter) ───────────
    base_qs = all_qs.filter(exclude_from_summary=False)
    if year is not None and month_num is not None:
        base_qs = base_qs.filter(date__year=year, date__month=month_num)

    # ── Uncategorised total (no label) ────────────────────────────────────────
    uncategorised_agg = base_qs.filter(label__isnull=True).aggregate(total=Sum('amount'))
    uncategorised_total = float(uncategorised_agg['total'] or Decimal('0'))

    # ── Labelled aggregation ──────────────────────────────────────────────────
    # Group by label — pull id, name, color, category in one query.
    labelled_qs = (
        base_qs.filter(label__isnull=False)
        .values(
            'label__id',
            'label__name',
            'label__color',
            'label__category_id',
            'label__category__name',
            'label__category__type',
        )
        .annotate(total=Sum('amount'))
    )

    earnings_labels: list[LabelSummarySchema] = []
    spending_labels: list[LabelSummarySchema] = []

    for row in labelled_qs:
        total_val = float(row['total'] or Decimal('0'))
        label_row = LabelSummarySchema(
            label_id=row['label__id'],
            label_name=row['label__name'],
            label_color=row['label__color'],
            category_id=row['label__category_id'],
            category_name=row['label__category__name'] or '',
            total=total_val,
        )

        if _is_earning(row['label__category__type'], total_val):
            earnings_labels.append(label_row)
        else:
            spending_labels.append(label_row)

    earnings_categories = _build_category_rows(earnings_labels)
    spending_categories = _build_category_rows(spending_labels)

    all_labelled_total = sum(r.total for r in earnings_labels + spending_labels)
    net_total = all_labelled_total + uncategorised_total

    logger.debug(
        'Summary for household %s month=%s: earnings=%d labels, spending=%d labels',
        household_id,
        month,
        len(earnings_labels),
        len(spending_labels),
    )

    return SummarySchema(
        earnings=earnings_categories,
        spending=spending_categories,
        total=float(net_total),
        balance=float(net_total),
        uncategorised_total=uncategorised_total,
        earliest_transaction_date=earliest_transaction_date,
    )


# ── GET /summary/year/ ────────────────────────────────────────────────────────


def _sum_months(rows: list[list[Decimal]]) -> list[Decimal]:
    """Adds 12-month rows together column by column."""
    return [sum((row[i] for row in rows), Decimal('0')) for i in range(12)]


def _build_year_section(labels: list[dict]) -> YearSectionSchema:
    """Groups per-label month rows into categories, with totals at each level.

    Same ordering as _build_category_rows: alphabetical, uncategorised last.
    Sums stay in Decimal and are converted to float only for the response.
    """
    buckets: dict[int | None, list[dict]] = defaultdict(list)
    for label in labels:
        buckets[label['category_id']].append(label)

    categories: list[YearCategorySummarySchema] = []
    for category_id, bucket in sorted(
        buckets.items(),
        key=lambda item: (item[1][0]['category_name'] == '', item[1][0]['category_name']),
    ):
        monthly = _sum_months([label['monthly'] for label in bucket])
        categories.append(
            YearCategorySummarySchema(
                category_id=category_id,
                category_name=bucket[0]['category_name'],
                monthly=[float(value) for value in monthly],
                total=float(sum(monthly)),
                labels=[
                    YearLabelSummarySchema(
                        label_id=label['label_id'],
                        label_name=label['label_name'],
                        label_color=label['label_color'],
                        category_id=category_id,
                        category_name=label['category_name'],
                        monthly=[float(value) for value in label['monthly']],
                        monthly_counts=label['monthly_counts'],
                        total=float(sum(label['monthly'])),
                    )
                    for label in sorted(bucket, key=lambda label: label['label_name'])
                ],
            )
        )

    section_monthly = _sum_months([label['monthly'] for label in labels])
    return YearSectionSchema(
        monthly=[float(value) for value in section_monthly],
        total=float(sum(section_monthly)),
        categories=categories,
    )


@router.get('/summary/year/', response=YearSummarySchema)
def get_year_summary(request, household_id: int, year: int):
    """Returns a household's calendar year aggregated by label and month.

    Follows the same rules as get_summary: transactions flagged
    ``exclude_from_summary`` are left out, category type decides the section,
    and unlabelled transactions are reported separately. A label with no
    category is placed by the sign of its total for the whole year.

    Args:
        request:      The HTTP request object. Must be authenticated.
        household_id: The household whose transactions to summarise.
        year:         Calendar year, e.g. 2026.

    Returns:
        YearSummarySchema, where each monthly list has 12 entries.

    Raises:
        HttpError: 400 if ``year`` is not a valid calendar year.
        HttpError: 403 if the requesting user is not a member of the household.
        HttpError: 404 if the household does not exist.
    """
    all_qs = _household_transactions(request, household_id)

    if not MINYEAR <= year <= MAXYEAR:
        raise HttpError(400, 'year must be a valid calendar year.')

    rows = (
        all_qs.filter(exclude_from_summary=False, date__year=year)
        .annotate(month=ExtractMonth('date'))
        .values(
            'month',
            'label__id',
            'label__name',
            'label__color',
            'label__category_id',
            'label__category__name',
            'label__category__type',
        )
        .annotate(total=Sum('amount'), count=Count('id'))
    )

    uncategorised = [Decimal('0')] * 12
    labels: dict[int, dict] = {}
    for row in rows:
        month_index = row['month'] - 1
        label_id = row['label__id']
        if label_id is None:
            uncategorised[month_index] += row['total']
            continue
        label = labels.setdefault(
            label_id,
            {
                'label_id': label_id,
                'label_name': row['label__name'],
                'label_color': row['label__color'],
                'category_id': row['label__category_id'],
                'category_name': row['label__category__name'] or '',
                'category_type': row['label__category__type'],
                'monthly': [Decimal('0')] * 12,
                'monthly_counts': [0] * 12,
            },
        )
        label['monthly'][month_index] += row['total']
        label['monthly_counts'][month_index] += row['count']

    earnings: list[dict] = []
    spending: list[dict] = []
    for label in labels.values():
        is_earning = _is_earning(label['category_type'], sum(label['monthly']))
        (earnings if is_earning else spending).append(label)

    balance = _sum_months([uncategorised, *(label['monthly'] for label in labels.values())])

    return YearSummarySchema(
        year=year,
        earnings=_build_year_section(earnings),
        spending=_build_year_section(spending),
        uncategorised_monthly=[float(value) for value in uncategorised],
        uncategorised_total=float(sum(uncategorised)),
        balance_monthly=[float(value) for value in balance],
        balance=float(sum(balance)),
        earliest_transaction_date=_earliest_transaction_date(all_qs),
    )
