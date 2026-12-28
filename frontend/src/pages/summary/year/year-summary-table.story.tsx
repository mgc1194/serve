// pages/summary/year/year-summary-table.story.tsx

import type { Meta, StoryObj } from '@storybook/react';

import { YearSummaryTable } from '@pages/summary/year/year-summary-table';
import { makeYearCategory, makeYearLabel, makeYearSummary } from '@serve/mocks';

const ALL_MONTHS = Array.from({ length: 12 }, (_, i) => i + 1);
const everyMonth = (amount: number) => Object.fromEntries(ALL_MONTHS.map(m => [m, amount]));

const meta: Meta<typeof YearSummaryTable> = {
  title: 'Pages/Summary/YearSummaryTable',
  component: YearSummaryTable,
  args: {
    averageMonths: 12,
    availableMonths: ALL_MONTHS,
    onMonthClick: () => {},
    onLabelMonthClick: () => {},
    summary: makeYearSummary({
      earnings: [makeYearCategory(1, 'Income', [makeYearLabel(1, 'Paycheck', everyMonth(5200))])],
      spending: [
        makeYearCategory(2, 'Food', [
          makeYearLabel(2, 'Groceries', everyMonth(-620.35)),
          makeYearLabel(3, 'Restaurants', { 2: -140, 7: -310.5, 12: -95.2 }),
        ]),
        makeYearCategory(3, 'Home', [makeYearLabel(4, 'Mortgage', everyMonth(-1500))]),
      ],
    }),
  },
};

export default meta;
type Story = StoryObj<typeof YearSummaryTable>;

export const Default: Story = {};
export const LongNames: Story = {
  args: {
    summary: makeYearSummary({
      spending: [
        makeYearCategory(2, 'Category with a very long name '.repeat(3), [
          makeYearLabel(2, 'Unbroken'.repeat(12), everyMonth(-620.35)),
          makeYearLabel(3, 'A label whose name has many words '.repeat(3), { 2: -140, 3: 0 }),
        ]),
      ],
    }),
  },
};
export const Empty: Story = { args: { summary: makeYearSummary() } };
