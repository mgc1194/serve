// pages/summary/year/index.tsx — Year overview: every month side by side.
//
// Like MonthSummaryPage, the household comes from useActiveHousehold() and the
// period (`?year=2026`) lives in the URL.

import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Container,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Typography,
} from '@mui/material';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';

import { SwitchHouseholdButton } from '@components/switch-household-button';
import { useActiveHousehold } from '@context/active-household-context';
import { AppHeader } from '@layout/app-header';
import {
  availableMonths,
  formatMonthLabel,
  monthDateRange,
  parseYearStr,
  toMonthStr,
  yearRange,
} from '@pages/summary/date-utils';
import { LabelTransactionsDialog } from '@pages/summary/label-transactions-dialog';
import { SummaryViewToggle } from '@pages/summary/summary-view-toggle';
import { YearSummaryTable } from '@pages/summary/year/year-summary-table';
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
  // The URL can name a year outside the range (and the range is only known
  // once loaded), so always offer the selected one.
  const years = [...new Set([...yearRange(earliestDate), year])].sort((a, b) => b - a);
  const months = availableMonths(year, earliestDate);
  // Months that haven't happened yet, or that predate the household's first
  // transaction, would drag the average towards zero.
  const averageMonths = months.length;

  function openMonth(month: number) {
    navigate(`/summary?month=${toMonthStr(year, month)}`);
  }

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <AppHeader />
      <Container maxWidth={false} sx={{ py: 4 }}>
        <Button
          startIcon={<ArrowBackIcon />}
          onClick={() => navigate('/')}
          sx={{ mb: 3 }}
          variant="text"
          color="inherit"
        >
          Dashboard
        </Button>

        <Typography variant="h4" sx={{ mb: 1 }}>
          Year Overview
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          Every month side by side. Select an amount to see its transactions.
        </Typography>

        <Box sx={{ display: 'flex', gap: 2, mb: 3, flexWrap: 'wrap', alignItems: 'center' }}>
          <SwitchHouseholdButton />
          <SummaryViewToggle
            view="year"
            // The year's latest month, or the current month if it has none.
            onChange={() =>
              months.length > 0 ? openMonth(months[months.length - 1]) : navigate('/summary')
            }
          />
          <FormControl size="small" sx={{ minWidth: 110 }}>
            <InputLabel id="year-summary-year-label">Year</InputLabel>
            <Select
              labelId="year-summary-year-label"
              id="year-summary-year-select"
              value={year}
              label="Year"
              onChange={e => setSearchParams({ year: String(e.target.value) })}
            >
              {years.map(y => (
                <MenuItem key={y} value={y}>
                  {y}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        </Box>

        {error && (
          <Alert severity="error" sx={{ mb: 3 }}>
            {error instanceof ApiError ? error.message : 'Could not load the year summary.'}
          </Alert>
        )}

        {isLoading && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 8 }}>
            <CircularProgress />
          </Box>
        )}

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
      </Container>
    </Box>
  );
}
