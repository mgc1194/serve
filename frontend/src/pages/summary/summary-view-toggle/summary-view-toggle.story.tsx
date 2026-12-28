// pages/summary/summary-view-toggle/summary-view-toggle.story.tsx

import type { Meta, StoryObj } from '@storybook/react';

import { SummaryViewToggle } from '@pages/summary/summary-view-toggle';

const meta: Meta<typeof SummaryViewToggle> = {
  title: 'Pages/Summary/SummaryViewToggle',
  component: SummaryViewToggle,
  args: { onChange: () => {} },
};

export default meta;
type Story = StoryObj<typeof SummaryViewToggle>;

export const Month: Story = { args: { view: 'month' } };
export const Year: Story = { args: { view: 'year' } };
