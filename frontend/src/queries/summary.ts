// queries/summary.ts — TanStack Query hooks for the month and year
// summaries, backed by services/summary.ts.
//
// No staleTime: totals change whenever a transaction is imported or edited
// elsewhere in the app, and nothing invalidates these keys, so every mount
// refetches.

import { hashKey, useQuery } from '@tanstack/react-query';
import type { QueryClient, QueryKey } from '@tanstack/react-query';

import { useAuth } from '@context/auth-context';
import { ApiError, getSummary, getYearSummary } from '@services/summary';

/** Signed out, no longer a member, or the household is gone: final answers. */
function isAccessLost(error: unknown): error is ApiError {
  return error instanceof ApiError && (error.isUnauthorized || error.status === 404);
}

/**
 * Includes the user, as the cache outlives a sign-out: another account can't
 * see these summaries, and a late 401 from an old session can't clear theirs.
 */
function summaryKey(userId: number | undefined, ...rest: readonly unknown[]): QueryKey {
  return ['summary', userId, ...rest];
}

/**
 * Drops the summaries under `scope`, which the user may no longer see.
 * Without this, one could show while its own request is pending.
 *
 * The refusal can arrive after moving to another period, so the one on screen
 * is cleared and requested again, discarding any request made before the
 * refusal. That skips `deniedKey`, whose request is the one failing
 * (useSummaryQuery hides its data), and any that already failed, so that
 * queries denied together can't keep resetting each other.
 */
function forgetSummaries(client: QueryClient, scope: QueryKey, deniedKey: QueryKey) {
  client.removeQueries({ queryKey: scope, type: 'inactive' });
  void client.resetQueries({
    queryKey: scope,
    type: 'active',
    predicate: query =>
      query.state.status !== 'error' && query.queryHash !== hashKey(deniedKey),
  });
}

function useSummaryQuery<T>(
  householdId: number | undefined,
  period: { month: string } | { year: number },
  fetchSummary: (householdId: number) => Promise<T>,
) {
  const userId = useAuth().user?.id;

  const { data, error, isLoading, isPaused } = useQuery({
    queryKey: summaryKey(userId, householdId, period),
    queryFn: async ({ client, queryKey }) => {
      try {
        return await fetchSummary(householdId as number);
      } catch (err) {
        if (isAccessLost(err)) {
          // A 401 is about the whole session, the others about the household.
          const scope =
            err.status === 401 ? summaryKey(userId) : summaryKey(userId, householdId);
          forgetSummaries(client, scope, queryKey);
        }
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
