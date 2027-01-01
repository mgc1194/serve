// pages/summary/summary-page-layout/summary-page-layout.story.tsx

import { Paper } from '@mui/material';
import type { Meta, StoryObj } from '@storybook/react';

import { SummaryPageLayout } from '@pages/summary/summary-page-layout';
import { SummaryViewToggle } from '@pages/summary/summary-view-toggle';
import { makeHousehold, makeUser } from '@serve/mocks';

const meta: Meta<typeof SummaryPageLayout> = {
  title: 'Summary/SummaryPageLayout',
  component: SummaryPageLayout,
  parameters: {
    layout: 'fullscreen',
    router: true,
    auth: { user: makeUser({ households: [makeHousehold({ id: 1, name: 'Smith Household' })] }) },
  },
  args: {
    title: 'Detailed Summary',
    description: 'Transactions aggregated by label and category.',
    controls: <SummaryViewToggle view="month" onChange={() => {}} />,
    error: null,
    isLoading: false,
    children: <Paper sx={{ p: 4 }}>Summary content</Paper>,
  },
};

export default meta;
type Story = StoryObj<typeof SummaryPageLayout>;

export const Default: Story = {};
export const FullWidth: Story = { args: { fullWidth: true } };
export const Loading: Story = { args: { isLoading: true, children: null } };
export const Offline: Story = { args: { isWaitingForConnection: true, children: null } };
export const Failed: Story = { args: { error: 'Could not load summary.', children: null } };
