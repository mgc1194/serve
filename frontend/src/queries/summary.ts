// queries/summary.ts — TanStack Query hooks for the month and year
// summaries, backed by services/summary.ts.
//
// No staleTime: totals change whenever a transaction is imported or edited
// elsewhere in the app, and nothing invalidates these keys, so every mount
// refetches.

import { useQuery } from '@tanstack/react-query';

import { ApiError, getSummary, getYearSummary } from '@services/summary';

// Retrying a denied request can't help, and would keep the cached summary on
// screen while it does. Otherwise, TanStack Query's default of 3.
function retryUnlessDenied(failureCount: number, error: Error): boolean {
  return !(error instanceof ApiError && error.isUnauthorized) && failureCount < 3;
}

/** `month` is an ISO "YYYY-MM" string. */
export function useMonthSummary(householdId: number | undefined, month: string) {
  return useQuery({
    queryKey: ['month-summary', householdId, month] as const,
    queryFn: () => getSummary({ household_id: householdId as number, month }),
    enabled: householdId !== undefined,
    retry: retryUnlessDenied,
  });
}

export function useYearSummary(householdId: number | undefined, year: number) {
  return useQuery({
    queryKey: ['year-summary', householdId, year] as const,
    queryFn: () => getYearSummary({ household_id: householdId as number, year }),
    enabled: householdId !== undefined,
    retry: retryUnlessDenied,
  });
}
