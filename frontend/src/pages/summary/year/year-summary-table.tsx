// pages/summary/year/year-summary-table.tsx — The year as one wide table:
// a row per category and label, a column per month, plus total and average.
//
// The header row and the first column stay in place while scrolling.

import {
  Box,
  Link,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from '@mui/material';
import { Fragment } from 'react';
import type { ReactNode } from 'react';

import { MONTH_NAMES } from '@pages/summary/date-utils';
import type { YearLabelSummary, YearSection, YearSummary } from '@serve/types/global';
import { formatCurrency } from '@utils/currency';

// Only negatives get a sign: with this many cells, a "+" on every positive
// amount is noise. Zero is a dash so months with activity stand out.
function formatAmount(value: number, zero = '–'): string {
  // Rounds the magnitude, as formatCurrency does: Math.round(-0.5) is 0.
  if (Math.round(Math.abs(value) * 100) === 0) return zero;
  return `${value < 0 ? '−' : ''}${formatCurrency(value)}`;
}

function balanceColor(value: number): string {
  return value < 0 ? 'error.main' : 'success.main';
}

interface AmountRowProps {
  name: ReactNode;
  monthly: number[];
  total: number;
  averageMonths: number;
  /** Applied to every cell; needs an opaque bgcolor, since the first cell is sticky. */
  cellSx: Record<string, string | number>;
  indent?: boolean;
  colorFor?: (value: number) => string;
  renderMonth?: (value: number, month: number) => ReactNode;
}

function AmountRow({
  name,
  monthly,
  total,
  averageMonths,
  cellSx,
  indent = false,
  colorFor,
  renderMonth,
}: AmountRowProps) {
  // 0 months (none has both started and followed the first transaction) has no
  // average: shown as a dash.
  const average = averageMonths > 0 ? total / averageMonths : 0;
  const amountSx = (value: number) => ({ color: colorFor?.(value) });

  return (
    <TableRow
      sx={{
        '& > th, & > td': { fontVariantNumeric: 'tabular-nums', ...cellSx },
        '& > td': { whiteSpace: 'nowrap' },
      }}
    >
      <TableCell
        component="th"
        scope="row"
        sx={{ position: 'sticky', left: 0, zIndex: 1 }}
      >
        {/* Bounded so a long name wraps instead of covering the months on a phone. */}
        <Box
          sx={{
            boxSizing: 'border-box',
            width: 'max-content',
            maxWidth: { xs: 140, sm: 260 },
            overflowWrap: 'anywhere',
            pl: indent ? 2 : 0,
          }}
        >
          {name}
        </Box>
      </TableCell>
      {monthly.map((value, i) => (
        <TableCell key={MONTH_NAMES[i]} align="right" sx={amountSx(value)}>
          {renderMonth ? renderMonth(value, i + 1) : formatAmount(value)}
        </TableCell>
      ))}
      <TableCell align="right" sx={amountSx(total)}>
        <strong>{formatAmount(total)}</strong>
      </TableCell>
      <TableCell align="right" sx={amountSx(average)}>
        {formatAmount(average)}
      </TableCell>
    </TableRow>
  );
}

const LABEL_CELL = { bgcolor: 'background.paper' };
const CATEGORY_CELL = { bgcolor: 'background.default', fontWeight: 600 };
const SECTION_CELL = { bgcolor: 'primary.main', color: 'primary.contrastText', fontWeight: 600 };
const BALANCE_CELL = {
  bgcolor: 'background.paper',
  fontWeight: 700,
  borderTop: '2px solid',
  borderTopColor: 'primary.main',
};

interface YearSummaryTableProps {
  summary: YearSummary;
  /** Number of months the average column divides by; 0 leaves it blank. */
  averageMonths: number;
  /** Months (1–12) whose header links to the monthly summary. */
  availableMonths: number[];
  onMonthClick: (month: number) => void;
  onLabelMonthClick: (label: YearLabelSummary, month: number) => void;
}

export function YearSummaryTable({
  summary,
  averageMonths,
  availableMonths,
  onMonthClick,
  onLabelMonthClick,
}: YearSummaryTableProps) {
  function renderSection(name: string, section: YearSection) {
    return (
      <>
        <AmountRow
          name={name}
          monthly={section.monthly}
          total={section.total}
          averageMonths={averageMonths}
          cellSx={SECTION_CELL}
        />
        {section.categories.map(category => (
          <Fragment key={category.category_id ?? 'uncategorised'}>
            <AmountRow
              name={category.category_name || 'Uncategorised'}
              monthly={category.monthly}
              total={category.total}
              averageMonths={averageMonths}
              cellSx={CATEGORY_CELL}
            />
            {category.labels.map(label => (
              <AmountRow
                key={label.label_id}
                name={
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <Box
                      sx={{
                        width: 10,
                        height: 10,
                        borderRadius: '50%',
                        bgcolor: label.label_color,
                        flexShrink: 0,
                      }}
                    />
                    {label.label_name}
                  </Box>
                }
                monthly={label.monthly}
                total={label.total}
                averageMonths={averageMonths}
                cellSx={LABEL_CELL}
                indent
                renderMonth={(value, month) =>
                  label.monthly_counts[month - 1] === 0 ? (
                    '–'
                  ) : (
                    <Link
                      component="button"
                      type="button"
                      color="inherit"
                      underline="hover"
                      onClick={() => onLabelMonthClick(label, month)}
                      aria-label={`${label.label_name}, ${MONTH_NAMES[month - 1]}: ${formatAmount(value, '$0.00')}. View transactions`}
                      sx={{ font: 'inherit', verticalAlign: 'baseline' }}
                    >
                      {formatAmount(value, '$0.00')}
                    </Link>
                  )
                }
              />
            ))}
          </Fragment>
        ))}
      </>
    );
  }

  const hasUnlabelled =
    summary.uncategorised_total !== 0 || summary.uncategorised_monthly.some(value => value !== 0);

  return (
    <TableContainer
      sx={{
        maxHeight: 'calc(100vh - 120px)',
        bgcolor: 'background.paper',
        border: '1px solid',
        borderColor: 'divider',
        borderRadius: 1,
      }}
    >
      <Table
        size="small"
        stickyHeader
        aria-label={`Summary by month for ${summary.year}`}
        sx={{ '& .MuiTableCell-root': { px: 1 } }}
      >
        <TableHead>
          <TableRow sx={{ '& > th': { bgcolor: 'background.paper', fontWeight: 700 } }}>
            {/* Above both the sticky header (2) and the sticky column (1). */}
            <TableCell sx={{ left: 0, zIndex: 3 }}>Label</TableCell>
            {MONTH_NAMES.map((name, i) => (
              <TableCell key={name} align="right">
                {availableMonths.includes(i + 1) ? (
                  <Link
                    component="button"
                    type="button"
                    color="inherit"
                    underline="hover"
                    onClick={() => onMonthClick(i + 1)}
                    aria-label={`Open ${name} ${summary.year}`}
                    sx={{ font: 'inherit', verticalAlign: 'baseline' }}
                  >
                    {name}
                  </Link>
                ) : (
                  name
                )}
              </TableCell>
            ))}
            <TableCell align="right">Total</TableCell>
            <TableCell align="right">Average</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {renderSection('Earnings', summary.earnings)}
          {renderSection('Spending', summary.spending)}
          {hasUnlabelled && (
            <AmountRow
              name="Unlabelled"
              monthly={summary.uncategorised_monthly}
              total={summary.uncategorised_total}
              averageMonths={averageMonths}
              cellSx={CATEGORY_CELL}
            />
          )}
          <AmountRow
            name="Balance"
            monthly={summary.balance_monthly}
            total={summary.balance}
            averageMonths={averageMonths}
            cellSx={BALANCE_CELL}
            colorFor={balanceColor}
          />
        </TableBody>
      </Table>
    </TableContainer>
  );
}
