// pages/summary/year/index.tsx — Year overview: every month side by side.
//
// Like MonthSummaryPage, the household comes from useActiveHousehold() and the
// period (`?year=2026`) lives in the URL.

import { Typography } from '@mui/material';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';

import { useActiveHousehold } from '@context/active-household-context';
import {
  availableMonths,
  formatMonthLabel,
  monthDateRange,
  parseYearStr,
  toMonthStr,
  yearOptions,
} from '@pages/summary/date-utils';
import { LabelTransactionsDialog } from '@pages/summary/label-transactions-dialog';
import { SummaryPageLayout } from '@pages/summary/summary-page-layout';
import { SummaryViewToggle } from '@pages/summary/summary-view-toggle';
import { YearSummaryTable } from '@pages/summary/year/year-summary-table';
import { YearSelect } from '@pages/summary/year-select';
import { useYearSummary } from '@serve/queries/summary';
import type { YearLabelSummary, YearSummary } from '@serve/types/global';
import { ApiError } from '@services/summary';

interface YearDetailsProps {
  householdId: number;
  year: number;
  summary: YearSummary;
  averageMonths: number;
  availableMonths: number[];
  onMonthClick: (month: number) => void;
}

/**
 * The table and the transactions dialog it opens. Rendered with a key of
 * household + year, so going Back/Forward to another year closes the dialog
 * instead of showing the same label's transactions for the wrong year.
 */
function YearDetails({ householdId, year, ...tableProps }: YearDetailsProps) {
  const [selected, setSelected] = useState<{ label: YearLabelSummary; month: number } | null>(null);

  const dialogMonth = selected?.month ?? 1;
  const { from: dateFrom, to: dateTo } = monthDateRange(year, dialogMonth);

  return (
    <>
      <YearSummaryTable
        {...tableProps}
        onLabelMonthClick={(label, month) => setSelected({ label, month })}
      />
      <LabelTransactionsDialog
        open={selected !== null}
        onClose={() => setSelected(null)}
        householdId={householdId}
        label={selected?.label ?? null}
        dateFrom={dateFrom}
        dateTo={dateTo}
        monthLabel={formatMonthLabel(toMonthStr(year, dialogMonth))}
      />
    </>
  );
}

export function YearSummaryPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeHousehold } = useActiveHousehold();
  const householdId = activeHousehold?.id;

  const year = parseYearStr(searchParams.get('year'));
  const { data: summary, error, isLoading } = useYearSummary(householdId, year);

  const earliestDate = summary?.earliest_transaction_date ?? null;
  const months = availableMonths(year, earliestDate);
  // Months that haven't happened yet, or that predate the household's first
  // transaction, would drag the average towards zero.
  const averageMonths = months.length;

  function openMonth(month: number) {
    navigate(`/summary?month=${toMonthStr(year, month)}`);
  }

  return (
    <SummaryPageLayout
      title="Year Overview"
      description="Every month side by side. Select an amount to see its transactions."
      fullWidth
      controls={
        <>
          <SummaryViewToggle
            view="year"
            // The year's latest month, or the current month if it has none.
            onChange={() =>
              months.length > 0 ? openMonth(months[months.length - 1]) : navigate('/summary')
            }
          />
          <YearSelect
            value={year}
            years={yearOptions(earliestDate, year)}
            onChange={y => setSearchParams({ year: String(y) })}
          />
        </>
      }
      error={
        error && (error instanceof ApiError ? error.message : 'Could not load the year summary.')
      }
      isLoading={isLoading}
    >
      {/* A failed refetch keeps the previous data, which must not stay on
          screen if access to the household was revoked. */}
      {householdId !== undefined && summary && !error && (
        <>
          <YearDetails
            key={`${householdId}-${year}`}
            householdId={householdId}
            year={year}
            summary={summary}
            averageMonths={averageMonths}
            availableMonths={months}
            onMonthClick={openMonth}
          />
          <Typography
            variant="caption"
            color="text.secondary"
            display="block"
            sx={{ mt: 2, textAlign: 'right' }}
          >
            {activeHousehold?.name} · {year}
            {averageMonths > 0 &&
              ` · Average over ${averageMonths} ${averageMonths === 1 ? 'month' : 'months'}`}
          </Typography>
        </>
      )}
    </SummaryPageLayout>
  );
}
