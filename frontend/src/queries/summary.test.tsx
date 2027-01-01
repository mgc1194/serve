// queries/summary.test.tsx — Retry and cache rules shared by both summaries.

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { makeYearSummary } from '@serve/mocks';
import { useYearSummary } from '@serve/queries/summary';
import { ApiError, getYearSummary } from '@services/summary';

vi.mock('@services/summary', async importOriginal => {
  const actual = await importOriginal<typeof import('@services/summary')>();
  return { ...actual, getYearSummary: vi.fn() };
});

const mockGetYearSummary = vi.mocked(getYearSummary);

/** Loads 2025 for households 1 and 2, then fails 2026 for household 1. */
async function failAfterCaching(error: Error) {
  const client = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  mockGetYearSummary.mockResolvedValue(makeYearSummary());
  const { result, rerender } = renderHook(({ id, year }) => useYearSummary(id, year), {
    wrapper,
    initialProps: { id: 2, year: 2025 },
  });
  await waitFor(() => expect(result.current.summary).toBeDefined());
  rerender({ id: 1, year: 2025 });
  await waitFor(() => expect(result.current.summary).toBeDefined());

  mockGetYearSummary.mockClear();
  mockGetYearSummary.mockRejectedValue(error);
  rerender({ id: 1, year: 2026 });
  await waitFor(() => expect(result.current.error).toBe(error));

  const isCached = (id: number) =>
    client.getQueryData(['summary', id, { year: 2025 }]) !== undefined;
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

  it('retries a server error and keeps the cache', async () => {
    const outcome = await failAfterCaching(new ApiError(500, 'Oops.'));
    expect(outcome).toEqual({ requests: 4, one: true, two: true });
  });
});
