// pages/summary/month/index.tsx — Detailed summary page.
//
// Household comes from the session-wide useActiveHousehold() context; only
// `month` remains URL-driven state.

import { Typography } from '@mui/material';
import { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';

import { useActiveHousehold } from '@context/active-household-context';
import {
  availableMonths,
  currentMonthStr,
  formatMonthLabel,
  monthDateRange,
  parseMonthStr,
  toMonthStr,
  yearOptions,
} from '@pages/summary/date-utils';
import { LabelTransactionsDialog } from '@pages/summary/label-transactions-dialog';
import type { LabelTransactionsDialogLabel } from '@pages/summary/label-transactions-dialog';
import { SummaryFilters } from '@pages/summary/month/summary-filters';
import { SummarySection } from '@pages/summary/month/summary-section';
import { SummaryTotalsBar } from '@pages/summary/month/summary-totals-bar';
import { SummaryPageLayout } from '@pages/summary/summary-page-layout';
import { SummaryViewToggle } from '@pages/summary/summary-view-toggle';
import { useMonthSummary } from '@serve/queries/summary';
import type { Summary } from '@serve/types/global';
import { ApiError } from '@services/summary';

interface MonthDetailsProps {
  householdId: number;
  year: number;
  month: number;
  summary: Summary;
  activeTab: 'spending' | 'earnings';
  onTabChange: (tab: 'spending' | 'earnings') => void;
}

/**
 * The month's figures and the transactions dialog they open. Rendered with a
 * key of household + month, so going Back/Forward to another month closes the
 * dialog instead of showing the same label's transactions for the wrong month.
 * The tab is controlled by the page, so that it does survive a month change.
 */
function MonthDetails({
  householdId,
  year,
  month,
  summary,
  activeTab,
  onTabChange,
}: MonthDetailsProps) {
  const [selectedLabel, setSelectedLabel] = useState<LabelTransactionsDialogLabel | null>(null);

  const { from: dateFrom, to: dateTo } = monthDateRange(year, month);
  const monthLabel = formatMonthLabel(toMonthStr(year, month));

  return (
    <>
      <SummaryTotalsBar summary={summary} />
      <SummarySection
        summary={summary}
        activeTab={activeTab}
        onTabChange={onTabChange}
        monthLabel={monthLabel}
        onLabelClick={setSelectedLabel}
      />
      <LabelTransactionsDialog
        open={selectedLabel !== null}
        onClose={() => setSelectedLabel(null)}
        householdId={householdId}
        label={selectedLabel}
        dateFrom={dateFrom}
        dateTo={dateTo}
        monthLabel={monthLabel}
      />
    </>
  );
}

export function MonthSummaryPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeHousehold } = useActiveHousehold();

  const householdId = activeHousehold?.id;

  // Sanitise the month URL param — parseMonthStr falls back to the current
  // month on invalid input, so we re-derive the canonical string from the
  // parsed result to keep the URL and state consistent.
  const rawMonthParam = searchParams.get('month') ?? currentMonthStr();
  const { year: selectedYear, month: selectedMonth } = parseMonthStr(rawMonthParam);
  const monthParam = toMonthStr(selectedYear, selectedMonth);

  const { data: summary, error, isLoading } = useMonthSummary(householdId, monthParam);

  const [activeTab, setActiveTab] = useState<'spending' | 'earnings'>('spending');

  // Earliest date comes from the last successful fetch — always household-wide,
  // unaffected by the month filter. Used to bound the year/month pickers.
  const earliestDate = summary?.earliest_transaction_date ?? null;

  const years = useMemo(
    () => yearOptions(earliestDate, selectedYear),
    [earliestDate, selectedYear],
  );
  const months = useMemo(
    () => availableMonths(selectedYear, earliestDate),
    [selectedYear, earliestDate],
  );

  function handleYearChange(year: number) {
    // Clamp selected month if it is not valid in the new year.
    const available = availableMonths(year, earliestDate);
    const newMonth = available.includes(selectedMonth) ? selectedMonth : available[0];
    if (newMonth !== undefined) {
      setSearchParams({ month: toMonthStr(year, newMonth) });
    }
  }

  function handleMonthChange(month: number) {
    setSearchParams({ month: toMonthStr(selectedYear, month) });
  }

  return (
    <SummaryPageLayout
      title="Detailed Summary"
      description="Transactions aggregated by label and category."
      controls={
        <>
          <SummaryViewToggle
            view="month"
            onChange={() => navigate(`/summary/year?year=${selectedYear}`)}
          />
          <SummaryFilters
            selectedYear={selectedYear}
            selectedMonth={selectedMonth}
            years={years}
            availableMonths={months}
            onYearChange={handleYearChange}
            onMonthChange={handleMonthChange}
          />
        </>
      }
      error={error && (error instanceof ApiError ? error.message : 'Could not load summary.')}
      isLoading={isLoading}
    >
      {/* A failed refetch keeps the previous data, which must not stay on
          screen if access to the household was revoked. */}
      {householdId !== undefined && summary && !error && (
        <>
          <MonthDetails
            key={`${householdId}-${monthParam}`}
            householdId={householdId}
            year={selectedYear}
            month={selectedMonth}
            summary={summary}
            activeTab={activeTab}
            onTabChange={setActiveTab}
          />
          <Typography
            variant="caption"
            color="text.secondary"
            display="block"
            sx={{ mt: 4, textAlign: 'right' }}
          >
            {activeHousehold?.name} · {formatMonthLabel(monthParam)}
          </Typography>
        </>
      )}
    </SummaryPageLayout>
  );
}
