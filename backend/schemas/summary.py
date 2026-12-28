"""
schemas/summary.py — API schemas for the summary endpoints.
"""

from ninja import Schema


class LabelSummarySchema(Schema):
    """Aggregated total for a single label."""

    label_id: int
    label_name: str
    label_color: str
    category_id: int | None
    category_name: str  # empty string when uncategorised
    total: float


class CategorySummarySchema(Schema):
    """A category header row with its nested label totals."""

    category_id: int | None
    category_name: str  # empty string for the "Uncategorised" bucket
    total: float
    labels: list[LabelSummarySchema]


class SummarySchema(Schema):
    """Top-level summary response for a household / month combination.

    earnings                  — labels whose assigned category is type EARNING. A label with no
                                category instead falls back to the sign of its own net total
                                (positive -> earnings), since there's no category type to defer
                                to. Because the split follows category type rather than sign, a
                                categorized label's total here can be negative (e.g. a clawback
                                under an earning category) — this is not a labelled/display bug.
    spending                  — labels whose assigned category is type SPENDING, with the same
                                sign-based fallback for uncategorized labels (negative -> spending).
                                A categorized label's total here can likewise be positive (e.g. a
                                refund or deposit filed under a spending category).
    total                     — net of all transactions in the summary (labelled + uncategorised_total)
    balance                   — alias for total (kept for parity with the Detailed view in the UI)
    uncategorised_total       — sum of transactions with no label at all
    earliest_transaction_date — ISO date string of the oldest transaction in the household,
                                or None when no transactions exist. Used by the frontend to
                                constrain the year/month pickers.
    """

    earnings: list[CategorySummarySchema]
    spending: list[CategorySummarySchema]
    total: float
    balance: float
    uncategorised_total: float
    earliest_transaction_date: str | None


class YearLabelSummarySchema(Schema):
    """One label's totals for each month of a year."""

    label_id: int
    label_name: str
    label_color: str
    category_id: int | None
    category_name: str  # empty string when uncategorised
    monthly: list[float]  # always 12 entries, January first
    monthly_counts: list[int]  # transactions per month; tells a zero net from an empty month
    total: float


class YearCategorySummarySchema(Schema):
    """A category header row with its nested label rows, month by month."""

    category_id: int | None
    category_name: str  # empty string for the "Uncategorised" bucket
    monthly: list[float]
    total: float
    labels: list[YearLabelSummarySchema]


class YearSectionSchema(Schema):
    """The earnings or spending half of the year, with its own totals."""

    monthly: list[float]
    total: float
    categories: list[YearCategorySummarySchema]


class YearSummarySchema(Schema):
    """A household's calendar year with every month side by side.

    earnings / spending       — split by category type, as in SummarySchema. A label with no
                                category is placed by the sign of its total for the whole year,
                                so it stays on one row; a single month of the monthly summary
                                may therefore show it in the other section.
    uncategorised_monthly     — per-month sum of transactions with no label at all
    balance_monthly           — per-month net of everything (labelled + unlabelled)
    earliest_transaction_date — same as in SummarySchema (household-wide, not limited to the year)

    Every ``*monthly`` list has 12 entries, January first; months without
    transactions are 0.
    """

    year: int
    earnings: YearSectionSchema
    spending: YearSectionSchema
    uncategorised_monthly: list[float]
    uncategorised_total: float
    balance_monthly: list[float]
    balance: float
    earliest_transaction_date: str | None
