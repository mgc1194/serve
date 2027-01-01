// queries/summary.ts — TanStack Query hooks for the month and year
// summaries, backed by services/summary.ts.
//
// No staleTime: totals change whenever a transaction is imported or edited
// elsewhere in the app, and nothing invalidates these keys, so every mount
// refetches.

import { useQuery } from '@tanstack/react-query';
import type { QueryClient } from '@tanstack/react-query';

import { ApiError, getSummary, getYearSummary } from '@services/summary';

/** Signed out, no longer a member, or the household is gone: final answers. */
function isAccessLost(error: unknown): error is ApiError {
  return error instanceof ApiError && (error.isUnauthorized || error.status === 404);
}

/**
 * Drops the cached summaries the user may no longer see, so that moving to
 * another period can't show one while its own request is pending: everything
 * after a 401, otherwise the household's. The active query is left for
 * TanStack Query to settle; useSummaryQuery hides its data.
 */
function forgetSummaries(client: QueryClient, householdId: number, error: ApiError) {
  client.removeQueries({
    queryKey: error.status === 401 ? ['summary'] : ['summary', householdId],
    type: 'inactive',
  });
}

function useSummaryQuery<T>(
  householdId: number | undefined,
  period: { month: string } | { year: number },
  fetchSummary: (householdId: number) => Promise<T>,
) {
  const { data, error, isLoading, isPaused } = useQuery({
    queryKey: ['summary', householdId, period] as const,
    queryFn: async ({ client }) => {
      const id = householdId as number;
      try {
        return await fetchSummary(id);
      } catch (err) {
        if (isAccessLost(err)) forgetSummaries(client, id, err);
        throw err;
      }
    },
    enabled: householdId !== undefined,
    // Otherwise, TanStack Query's default of 3.
    retry: (failureCount, err) => !isAccessLost(err) && failureCount < 3,
  });

  return {
    // A failed refetch keeps the previous data, which must not stay on screen
    // if access to the household was lost.
    summary: error ? undefined : data,
    error,
    isLoading,
    /** Nothing to show yet, and the request is on hold until the browser is online. */
    isWaitingForConnection: isPaused && !data && !error,
  };
}

/** `month` is an ISO "YYYY-MM" string. */
export function useMonthSummary(householdId: number | undefined, month: string) {
  return useSummaryQuery(householdId, { month }, id => getSummary({ household_id: id, month }));
}

export function useYearSummary(householdId: number | undefined, year: number) {
  return useSummaryQuery(householdId, { year }, id => getYearSummary({ household_id: id, year }));
}
