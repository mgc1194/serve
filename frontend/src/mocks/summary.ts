// src/mocks/summary.ts — Mocks for the year summary types.
//
// Totals are derived from the label rows so a mock can't contradict itself.

import type {
  YearCategorySummary,
  YearLabelSummary,
  YearSection,
  YearSummary,
} from '@serve/types/global';
import { sumCurrency } from '@utils/currency';

const EMPTY_MONTHS: number[] = Array(12).fill(0);

function sumMonths(rows: number[][]): number[] {
  return EMPTY_MONTHS.map((_, i) => sumCurrency(rows.map(row => row[i])));
}

/**
 * `amounts` maps month numbers (1–12) to that month's total. Each listed month
 * counts as one transaction, so `{ 3: 0 }` is a month that nets to zero.
 */
export function makeYearLabel(
  label_id: number,
  label_name: string,
  amounts: Record<number, number>,
): YearLabelSummary {
  const monthly = EMPTY_MONTHS.map((_, i) => amounts[i + 1] ?? 0);
  return {
    label_id,
    label_name,
    label_color: '#6B7280',
    category_id: null,
    category_name: '',
    monthly,
    monthly_counts: EMPTY_MONTHS.map((_, i) => (i + 1 in amounts ? 1 : 0)),
    total: sumCurrency(monthly),
  };
}

export function makeYearCategory(
  category_id: number | null,
  category_name: string,
  labels: YearLabelSummary[],
): YearCategorySummary {
  const monthly = sumMonths(labels.map(label => label.monthly));
  return {
    category_id,
    category_name,
    monthly,
    total: sumCurrency(monthly),
    labels: labels.map(label => ({ ...label, category_id, category_name })),
  };
}

function makeYearSection(categories: YearCategorySummary[]): YearSection {
  const monthly = sumMonths(categories.map(category => category.monthly));
  return { monthly, total: sumCurrency(monthly), categories };
}

export function makeYearSummary({
  year = 2025,
  earnings = [],
  spending = [],
  uncategorised_monthly = EMPTY_MONTHS,
  earliest_transaction_date = '2024-01-01',
}: {
  year?: number;
  earnings?: YearCategorySummary[];
  spending?: YearCategorySummary[];
  uncategorised_monthly?: number[];
  earliest_transaction_date?: string | null;
} = {}): YearSummary {
  const earningsSection = makeYearSection(earnings);
  const spendingSection = makeYearSection(spending);
  const balance_monthly = sumMonths([
    earningsSection.monthly,
    spendingSection.monthly,
    uncategorised_monthly,
  ]);
  return {
    year,
    earnings: earningsSection,
    spending: spendingSection,
    uncategorised_monthly,
    uncategorised_total: sumCurrency(uncategorised_monthly),
    balance_monthly,
    balance: sumCurrency(balance_monthly),
    earliest_transaction_date,
  };
}
