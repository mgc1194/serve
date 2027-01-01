// pages/summary/year/year.test.tsx — Unit tests for the year overview page.

import { focusManager, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ActiveHouseholdProvider } from '@context/active-household-context';
import { AuthProvider } from '@context/auth-context';
import { YearSummaryPage } from '@pages/summary/year';
import {
  makeHousehold,
  makeUser,
  makeYearCategory,
  makeYearLabel,
  makeYearSummary,
} from '@serve/mocks';
import { ApiError, getYearSummary } from '@services/summary';
import * as transactionsService from '@services/transactions';

vi.mock('@services/summary', async importOriginal => {
  const actual = await importOriginal<typeof import('@services/summary')>();
  return { ...actual, getYearSummary: vi.fn() };
});
vi.mock('@services/transactions', async importOriginal => {
  const actual = await importOriginal<typeof import('@services/transactions')>();
  return { ...actual, listTransactions: vi.fn() };
});
vi.mock('@layout/app-header', () => ({ AppHeader: () => <header /> }));

const mockGetYearSummary = vi.mocked(getYearSummary);

// Past years only, so results don't depend on today's date.
const SUMMARY = makeYearSummary({
  year: 2025,
  earnings: [makeYearCategory(1, 'Income', [makeYearLabel(1, 'Paycheck', { 1: 2400, 2: 1200 })])],
  spending: [makeYearCategory(2, 'Food', [makeYearLabel(2, 'Groceries', { 2: -1500.5 })])],
});

function CurrentUrl() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <div data-testid="url">{pathname + search}</div>
      <button type="button" data-testid="browser-back" onClick={() => navigate(-1)} />
    </>
  );
}

function renderPage(url = '/summary/year?year=2025') {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[url]}>
        <AuthProvider
          value={{
            user: makeUser({ households: [makeHousehold({ id: 1 })] }),
            setUser: vi.fn(),
            isLoading: false,
            sessionError: false,
          }}
        >
          <ActiveHouseholdProvider>
            <Routes>
              <Route path="/summary/year" element={<YearSummaryPage />} />
              <Route path="*" element={null} />
            </Routes>
            <CurrentUrl />
          </ActiveHouseholdProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** The text of every cell in the row whose header is `name`, header excluded. */
async function rowCells(name: string) {
  const header = await screen.findByRole('rowheader', { name });
  const row = header.closest('tr') as HTMLElement;
  return within(row).getAllByRole('cell').map(cell => cell.textContent);
}

const dashes = (count: number) => Array(count).fill('–');

afterEach(() => {
  vi.useRealTimers();
  focusManager.setFocused(undefined);
});

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  mockGetYearSummary.mockResolvedValue(SUMMARY);
});

describe('YearSummaryPage rendering', () => {
  it('requests the year from the URL', async () => {
    renderPage();
    await screen.findByRole('table');
    expect(mockGetYearSummary).toHaveBeenCalledWith({ household_id: 1, year: 2025 });
  });

  it('shows twelve months, the total and the average for each row', async () => {
    renderPage();
    expect(await rowCells('Paycheck')).toEqual([
      '$2,400.00', '$1,200.00', ...dashes(10), '$3,600.00', '$300.00',
    ]);
    expect(await rowCells('Spending')).toEqual([
      '–', '−$1,500.50', ...dashes(10), '−$1,500.50', '−$125.04',
    ]);
    expect(await rowCells('Balance')).toEqual([
      '$2,400.00', '−$300.50', ...dashes(10), '$2,099.50', '$174.96',
    ]);
  });

  it('averages only over months since the first transaction', async () => {
    mockGetYearSummary.mockResolvedValue({ ...SUMMARY, earliest_transaction_date: '2025-07-10' });
    renderPage();
    expect((await rowCells('Paycheck')).at(-1)).toBe('$600.00');
    expect(screen.getByText(/average over 6 months/i)).toBeDefined();
  });

  it('shows the unlabelled row only when there are unlabelled amounts', async () => {
    renderPage();
    await screen.findByRole('table');
    expect(screen.queryByRole('rowheader', { name: 'Unlabelled' })).toBeNull();
  });

  it('shows unlabelled amounts that cancel out over the year', async () => {
    const uncategorised_monthly = [50, -50, ...Array(10).fill(0)];
    mockGetYearSummary.mockResolvedValue(makeYearSummary({ uncategorised_monthly }));
    renderPage();
    expect((await rowCells('Unlabelled')).slice(0, 2)).toEqual(['$50.00', '−$50.00']);
  });

  it.each([
    [-0.01, '−$0.01'],
    [0.01, '$0.01'],
  ])('does not hide a half-cent average of %s over two months', async (amount, expected) => {
    mockGetYearSummary.mockResolvedValue(
      makeYearSummary({
        spending: [makeYearCategory(2, 'Food', [makeYearLabel(2, 'Groceries', { 11: amount })])],
        earliest_transaction_date: '2025-11-01',
      }),
    );
    renderPage();
    expect((await rowCells('Groceries')).at(-1)).toBe(expected);
  });

  it('shows no average when every transaction is in the future', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2025-03-15T12:00:00') });
    mockGetYearSummary.mockResolvedValue({ ...SUMMARY, earliest_transaction_date: '2025-07-10' });
    renderPage();
    expect((await rowCells('Paycheck')).slice(-2)).toEqual(['$3,600.00', '–']);
    expect(screen.queryByText(/average over/i)).toBeNull();
  });

  it('offers no months or average for a year before the first transaction', async () => {
    mockGetYearSummary.mockResolvedValue(makeYearSummary({ year: 2023 }));
    renderPage('/summary/year?year=2023');
    await screen.findByRole('table');
    expect(screen.queryByRole('button', { name: /^open /i })).toBeNull();
    expect(screen.queryByText(/average over/i)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Month' }));
    expect(screen.getByTestId('url').textContent).toBe('/summary');
  });

  it('hides the loaded summary when a refetch is denied', async () => {
    renderPage();
    await screen.findByRole('table');
    mockGetYearSummary.mockRejectedValue(new ApiError(403, 'Not a member.'));
    focusManager.setFocused(false);
    focusManager.setFocused(true);
    expect(await screen.findByText('Not a member.')).toBeDefined();
    expect(screen.queryByRole('table')).toBeNull();
    expect(mockGetYearSummary).toHaveBeenCalledTimes(2);
  });

  it('keeps a month that nets to zero clickable, unlike an empty one', async () => {
    mockGetYearSummary.mockResolvedValue(
      makeYearSummary({
        spending: [makeYearCategory(2, 'Food', [makeYearLabel(2, 'Groceries', { 3: 0 })])],
      }),
    );
    renderPage();
    const button = await screen.findByRole('button', { name: /^groceries,/i });
    expect(button.textContent).toBe('$0.00');
    expect(button.getAttribute('aria-label')).toContain('March');
    expect((await rowCells('Groceries')).slice(0, 4)).toEqual(['–', '–', '$0.00', '–']);
  });

  it('shows the API error message', async () => {
    mockGetYearSummary.mockRejectedValue(new ApiError(403, 'Not a member.'));
    renderPage();
    expect(await screen.findByText('Not a member.')).toBeDefined();
  });
});

describe('YearSummaryPage interactions', () => {
  it("opens a label's transactions for the clicked month", async () => {
    const listTransactions = vi.mocked(transactionsService.listTransactions);
    listTransactions.mockResolvedValue({
      results: [], count: 0, offset: 0, next_cursor: null, previous_cursor: null,
      sort: 'date', sort_dir: 'desc',
    });
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: /groceries, february/i }));
    await waitFor(() =>
      expect(listTransactions).toHaveBeenCalledWith({
        household_id: 1,
        label_id: 2,
        date_from: '2025-02-01',
        date_to: '2025-02-28',
        exclude_from_summary: false,
      }),
    );
  });

  it('closes the transactions dialog when browser Back changes the year', async () => {
    const listTransactions = vi.mocked(transactionsService.listTransactions);
    listTransactions.mockReturnValue(new Promise(() => {}));
    renderPage('/summary/year?year=2024');
    await screen.findByRole('table');
    fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Year' }));
    fireEvent.click(screen.getByRole('option', { name: '2025' }));
    fireEvent.click(await screen.findByRole('button', { name: /groceries, february/i }));
    await screen.findByRole('dialog');

    fireEvent.click(screen.getByTestId('browser-back'));

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByTestId('url').textContent).toBe('/summary/year?year=2024');
    expect(listTransactions).toHaveBeenCalledOnce();
  });

  it('links each month header to the monthly summary', async () => {
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Open March 2025' }));
    expect(screen.getByTestId('url').textContent).toBe('/summary?month=2025-03');
  });

  it('switches back to the monthly view within the same year', async () => {
    renderPage();
    await screen.findByRole('table');
    fireEvent.click(screen.getByRole('button', { name: 'Month' }));
    expect(screen.getByTestId('url').textContent).toBe('/summary?month=2025-12');
  });

  it('loads another year when it is picked', async () => {
    renderPage();
    await screen.findByRole('table');
    fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Year' }));
    fireEvent.click(screen.getByRole('option', { name: '2024' }));
    await waitFor(() =>
      expect(mockGetYearSummary).toHaveBeenCalledWith({ household_id: 1, year: 2024 }),
    );
    expect(screen.getByTestId('url').textContent).toBe('/summary/year?year=2024');
  });
});
