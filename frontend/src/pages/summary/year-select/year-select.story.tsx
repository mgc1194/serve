// pages/summary/year-select/year-select.story.tsx

import type { Meta, StoryObj } from '@storybook/react';

import { YearSelect } from '@pages/summary/year-select';

const meta: Meta<typeof YearSelect> = {
  title: 'Summary/YearSelect',
  component: YearSelect,
  parameters: { layout: 'padded' },
  args: { value: 2026, years: [2026, 2025, 2024], onChange: () => {} },
};

export default meta;
type Story = StoryObj<typeof YearSelect>;

export const Default: Story = {};
