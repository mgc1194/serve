// queries/summary.ts — TanStack Query hook for the year summary, backed by
// services/summary.ts.
//
// No staleTime: totals change whenever a transaction is imported or edited
// elsewhere in the app, and nothing invalidates this key, so every mount
// refetches.

import { useQuery } from '@tanstack/react-query';

import { getYearSummary } from '@services/summary';

export function useYearSummary(householdId: number | undefined, year: number) {
  return useQuery({
    queryKey: ['year-summary', householdId, year] as const,
    queryFn: () => getYearSummary({ household_id: householdId as number, year }),
    enabled: householdId !== undefined,
  });
}
