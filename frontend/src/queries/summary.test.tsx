// queries/summary.test.tsx — Retry and cache rules shared by both summaries.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { AuthProvider, useAuth } from '@context/auth-context';
import { makeUser, makeYearSummary } from '@serve/mocks';
import { useYearSummary } from '@serve/queries/summary';
import type { YearSummary } from '@serve/types/global';
import { ApiError, getYearSummary } from '@services/summary';

vi.mock('@services/summary', async importOriginal => {
  const actual = await importOriginal<typeof import('@services/summary')>();
  return { ...actual, getYearSummary: vi.fn() };
});

const mockGetYearSummary = vi.mocked(getYearSummary);

const USER = makeUser({ id: 1 });
const OTHER_USER = makeUser({ id: 2 });

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function setup(initialProps: { id: number; year: number }) {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <AuthProvider
        value={{ user: USER, setUser: () => {}, isLoading: false, sessionError: false }}
      >
        {children}
      </AuthProvider>
    </QueryClientProvider>
  );
  const hook = renderHook(
    ({ id, year }) => ({ ...useYearSummary(id, year), setUser: useAuth().setUser }),
    { wrapper, initialProps },
  );
  return { client, ...hook };
}

/** Loads 2025 for households 1 and 2, then fails 2026 for household 1. */
async function failAfterCaching(error: Error) {
  mockGetYearSummary.mockResolvedValue(makeYearSummary());
  const { client, result, rerender } = setup({ id: 2, year: 2025 });
  await waitFor(() => expect(result.current.summary).toBeDefined());
  rerender({ id: 1, year: 2025 });
  await waitFor(() => expect(result.current.summary).toBeDefined());

  mockGetYearSummary.mockClear();
  mockGetYearSummary.mockRejectedValue(error);
  rerender({ id: 1, year: 2026 });
  await waitFor(() => expect(result.current.error).toBe(error));

  const isCached = (id: number) =>
    client.getQueryData(['summary', USER.id, id, { year: 2025 }]) !== undefined;
  return { requests: mockGetYearSummary.mock.calls.length, one: isCached(1), two: isCached(2) };
}

beforeEach(() => vi.clearAllMocks());

describe('summary queries', () => {
  it.each([403, 404])("gives up on a %i and forgets that household's summaries", async status => {
    const outcome = await failAfterCaching(new ApiError(status, 'No access.'));
    expect(outcome).toEqual({ requests: 1, one: false, two: true });
  });

  it('gives up on a 401 and forgets every summary', async () => {
    const outcome = await failAfterCaching(new ApiError(401, 'Signed out.'));
    expect(outcome).toEqual({ requests: 1, one: false, two: false });
  });

  it('hides the cached period on screen when an earlier request is denied late', async () => {
    mockGetYearSummary.mockResolvedValue(makeYearSummary());
    const { result, rerender } = setup({ id: 1, year: 2025 });
    await waitFor(() => expect(result.current.summary).toBeDefined());

    // 2026 is still loading when the user goes back to 2025, which shows its
    // cached summary while refetching.
    const for2026 = deferred<YearSummary>();
    mockGetYearSummary.mockReturnValueOnce(for2026.promise);
    rerender({ id: 1, year: 2026 });
    mockGetYearSummary.mockReturnValue(new Promise(() => {}));
    rerender({ id: 1, year: 2025 });
    expect(result.current.summary).toBeDefined();

    const denied = new ApiError(403, 'No access.');
    mockGetYearSummary.mockRejectedValue(denied);
    for2026.reject(denied);

    await waitFor(() => expect(result.current.summary).toBeUndefined());
    // 2025 is asked for again, and reports the refusal itself.
    await waitFor(() => expect(result.current.error).toBe(denied));
    expect(mockGetYearSummary).toHaveBeenCalledTimes(4);
  });

  it('discards a request that was already in flight when access was denied', async () => {
    const for2026 = deferred<YearSummary>();
    const for2025 = deferred<YearSummary>();
    mockGetYearSummary
      .mockReturnValueOnce(for2026.promise)
      .mockReturnValueOnce(for2025.promise)
      .mockReturnValue(new Promise(() => {}));
    const { result, rerender } = setup({ id: 1, year: 2026 });
    rerender({ id: 1, year: 2025 });

    await act(async () => for2026.reject(new ApiError(403, 'No access.')));
    await waitFor(() => expect(mockGetYearSummary).toHaveBeenCalledTimes(3));
    await act(async () => for2025.resolve(makeYearSummary()));

    expect(result.current.summary).toBeUndefined();
    expect(result.current.isLoading).toBe(true);
  });

  it('does not show one account the summaries cached by another', async () => {
    mockGetYearSummary.mockResolvedValueOnce(makeYearSummary());
    const { result } = setup({ id: 1, year: 2025 });
    await waitFor(() => expect(result.current.summary).toBeDefined());

    mockGetYearSummary.mockReturnValue(new Promise(() => {}));
    act(() => result.current.setUser(OTHER_USER));

    expect(result.current.summary).toBeUndefined();
    expect(result.current.isLoading).toBe(true);
  });

  it("ignores a late 401 from the previous account's session", async () => {
    const fromOldSession = deferred<YearSummary>();
    mockGetYearSummary
      .mockReturnValueOnce(fromOldSession.promise)
      .mockResolvedValue(makeYearSummary());
    const { result } = setup({ id: 1, year: 2025 });
    act(() => result.current.setUser(OTHER_USER));
    await waitFor(() => expect(result.current.summary).toBeDefined());

    await act(async () => fromOldSession.reject(new ApiError(401, 'Signed out.')));

    expect(result.current.summary).toBeDefined();
    expect(mockGetYearSummary).toHaveBeenCalledTimes(2);
  });

  it('retries a server error and keeps the cache', async () => {
    const outcome = await failAfterCaching(new ApiError(500, 'Oops.'));
    expect(outcome).toEqual({ requests: 4, one: true, two: true });
  });
});
