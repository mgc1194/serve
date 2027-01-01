// pages/summary/month/index.tsx — Detailed summary page.
//
// Household comes from the session-wide useActiveHousehold() context; only
// `month` remains URL-driven state.
// Rendering is delegated to SummaryFilters, SummaryTotalsBar, and SummarySection.

import { Typography } from '@mui/material';
import { useEffect, useMemo, useState } from 'react';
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
import type { Summary } from '@serve/types/global';
import { ApiError, getSummary } from '@services/summary';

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
  const { from: monthDateFrom, to: monthDateTo } = monthDateRange(selectedYear, selectedMonth);

  const [summary, setSummary] = useState<Summary | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'spending' | 'earnings'>('spending');
  const [selectedLabel, setSelectedLabel] = useState<LabelTransactionsDialogLabel | null>(null);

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

  useEffect(() => {
    let ignore = false;

    if (householdId === undefined) {
      // Resets summary state; part of the same synchronize-with-fetch effect
      // as the loading branch below.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setSummary(null);
      setIsLoading(false);
      return () => {
        ignore = true;
      };
    }

    setIsLoading(true);
    setError(null);
    setSummary(null);

    getSummary({ household_id: householdId, month: monthParam })
      .then(data => {
        if (!ignore) setSummary(data);
      })
      .catch(err => {
        if (!ignore) {
          setError(err instanceof ApiError ? err.message : 'Could not load summary.');
        }
      })
      .finally(() => {
        if (!ignore) setIsLoading(false);
      });

    return () => {
      ignore = true;
    };
  }, [householdId, monthParam]);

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
      error={error}
      isLoading={isLoading}
    >
      {!isLoading && summary != null && (
        <>
          <SummaryTotalsBar summary={summary} />

          <SummarySection
            summary={summary}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            monthLabel={formatMonthLabel(monthParam)}
            onLabelClick={setSelectedLabel}
          />

          {activeHousehold && (
            <Typography
              variant="caption"
              color="text.secondary"
              display="block"
              sx={{ mt: 4, textAlign: 'right' }}
            >
              {activeHousehold.name} · {formatMonthLabel(monthParam)}
            </Typography>
          )}
        </>
      )}

      {householdId !== undefined && (
        <LabelTransactionsDialog
          open={selectedLabel !== null}
          onClose={() => setSelectedLabel(null)}
          householdId={householdId}
          label={selectedLabel}
          dateFrom={monthDateFrom}
          dateTo={monthDateTo}
          monthLabel={formatMonthLabel(monthParam)}
        />
      )}
    </SummaryPageLayout>
  );
}
