// pages/summary/summary-page-layout/index.tsx — The page shell shared by the
// month and year summaries: header, title, controls, and load/error states.

import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import { Alert, Box, Button, CircularProgress, Container, Typography } from '@mui/material';
import type { ReactNode } from 'react';
import { useNavigate } from 'react-router';

import { SwitchHouseholdButton } from '@components/switch-household-button';
import { AppHeader } from '@layout/app-header';

interface SummaryPageLayoutProps {
  title: string;
  description: string;
  /** Use the full window width, for content that needs the room. */
  fullWidth?: boolean;
  /** Shown after the household switcher, which every summary has. */
  controls: ReactNode;
  error: string | null;
  isLoading: boolean;
  isWaitingForConnection?: boolean;
  /** The caller decides when there is something to show, e.g. not on error. */
  children: ReactNode;
}

export function SummaryPageLayout({
  title,
  description,
  fullWidth = false,
  controls,
  error,
  isLoading,
  isWaitingForConnection = false,
  children,
}: SummaryPageLayoutProps) {
  const navigate = useNavigate();

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: 'background.default' }}>
      <AppHeader />
      <Container maxWidth={fullWidth ? false : 'md'} sx={{ py: 4 }}>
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
          {title}
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          {description}
        </Typography>

        <Box
          sx={{
            display: 'flex',
            gap: 2,
            mb: fullWidth ? 3 : 4,
            flexWrap: 'wrap',
            alignItems: 'center',
          }}
        >
          <SwitchHouseholdButton />
          {controls}
        </Box>

        {error && (
          <Alert severity="error" sx={{ mb: 3 }}>
            {error}
          </Alert>
        )}

        {isWaitingForConnection && (
          <Alert severity="info" sx={{ mb: 3 }}>
            You appear to be offline. The summary will load once you reconnect.
          </Alert>
        )}

        {isLoading && (
          <Box sx={{ display: 'flex', justifyContent: 'center', py: 8 }}>
            <CircularProgress />
          </Box>
        )}

        {children}
      </Container>
    </Box>
  );
}
