// pages/summary/summary-view-toggle/index.tsx — Switches between the monthly
// summary (/summary) and the year overview (/summary/year).

import { ToggleButton, ToggleButtonGroup } from '@mui/material';

export type SummaryView = 'month' | 'year';

interface SummaryViewToggleProps {
  view: SummaryView;
  onChange: (view: SummaryView) => void;
}

export function SummaryViewToggle({ view, onChange }: SummaryViewToggleProps) {
  return (
    <ToggleButtonGroup
      exclusive
      size="small"
      color="primary"
      value={view}
      aria-label="Summary view"
      // MUI passes null when the already-selected button is clicked.
      onChange={(_e, next: SummaryView | null) => {
        if (next !== null) onChange(next);
      }}
      sx={{ bgcolor: 'background.paper', '& .MuiToggleButton-root': { height: 40, px: 2 } }}
    >
      <ToggleButton value="month">Month</ToggleButton>
      <ToggleButton value="year">Year</ToggleButton>
    </ToggleButtonGroup>
  );
}
