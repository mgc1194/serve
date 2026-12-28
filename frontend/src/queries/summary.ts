// queries/summary.ts — TanStack Query hook for the year summary, backed by
// services/summary.ts.
//
// No staleTime: totals change whenever a transaction is imported or edited
// elsewhere in the app, and nothing invalidates this key, so every mount
// refetches.

import { useQuery } from '@tanstack/react-query';

import { ApiError, getYearSummary } from '@services/summary';

export function useYearSummary(householdId: number | undefined, year: number) {
  return useQuery({
    queryKey: ['year-summary', householdId, year] as const,
    queryFn: () => getYearSummary({ household_id: householdId as number, year }),
    enabled: householdId !== undefined,
    // Retrying a denied request can't help, and would keep the cached summary
    // on screen while it does. Otherwise, TanStack Query's default of 3.
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.isUnauthorized) && failureCount < 3,
  });
}
