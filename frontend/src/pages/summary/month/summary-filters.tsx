// pages/summary/month/summary-filters.tsx — Year and month pickers.
//
// Household is chosen session-wide via SwitchHouseholdButton, rendered
// alongside this component by MonthSummaryPage.

import { Box, FormControl, InputLabel, MenuItem, Select } from '@mui/material';

import { MONTH_NAMES } from '@pages/summary/date-utils';
import { YearSelect } from '@pages/summary/year-select';

interface SummaryFiltersProps {
  selectedYear: number;
  selectedMonth: number;
  years: number[];
  availableMonths: number[];
  onYearChange: (year: number) => void;
  onMonthChange: (month: number) => void;
}

export function SummaryFilters({
  selectedYear,
  selectedMonth,
  years,
  availableMonths,
  onYearChange,
  onMonthChange,
}: SummaryFiltersProps) {
  return (
    <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap', alignItems: 'center' }}>
      <YearSelect value={selectedYear} years={years} onChange={onYearChange} />

      <FormControl size="small" sx={{ minWidth: 140 }}>
        <InputLabel id="summary-month-label">Month</InputLabel>
        <Select
          labelId="summary-month-label"
          id="summary-month-select"
          value={selectedMonth}
          label="Month"
          onChange={e => onMonthChange(Number(e.target.value))}
        >
          {MONTH_NAMES.map((name, i) => {
            const m = i + 1;
            return (
              <MenuItem key={m} value={m} disabled={!availableMonths.includes(m)}>
                {name}
              </MenuItem>
            );
          })}
        </Select>
      </FormControl>
    </Box>
  );
}
