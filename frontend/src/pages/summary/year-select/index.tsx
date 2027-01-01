// pages/summary/year-select/index.tsx — Year picker shared by the month and
// year summaries. See yearOptions in date-utils.ts for the list it expects.

import { FormControl, InputLabel, MenuItem, Select } from '@mui/material';

interface YearSelectProps {
  value: number;
  /** Must include `value`, or the picker shows up blank. */
  years: number[];
  onChange: (year: number) => void;
}

export function YearSelect({ value, years, onChange }: YearSelectProps) {
  return (
    <FormControl size="small" sx={{ minWidth: 110 }}>
      <InputLabel id="summary-year-label">Year</InputLabel>
      <Select
        labelId="summary-year-label"
        id="summary-year-select"
        value={value}
        label="Year"
        onChange={e => onChange(Number(e.target.value))}
      >
        {years.map(y => (
          <MenuItem key={y} value={y}>
            {y}
          </MenuItem>
        ))}
      </Select>
    </FormControl>
  );
}
