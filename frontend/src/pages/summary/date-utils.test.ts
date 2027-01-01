// pages/summary/date-utils.test.ts — Unit tests for summary date utilities.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  availableMonths,
  currentMonthStr,
  formatMonthLabel,
  monthDateRange,
  parseMonthStr,
  parseYearStr,
  toMonthStr,
  yearOptions,
  yearRange,
} from './date-utils';

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Pin the current date so tests are deterministic. */
function mockNow(isoDate: string) {
  vi.setSystemTime(new Date(isoDate));
}

beforeEach(() => {
  vi.useFakeTimers();
  mockNow('2026-03-15');
});

afterEach(() => vi.useRealTimers());

// ── toMonthStr ────────────────────────────────────────────────────────────────

describe('toMonthStr', () => {
  it('pads single-digit months with a leading zero', () => {
    expect(toMonthStr(2026, 3)).toBe('2026-03');
  });

  it('does not pad two-digit months', () => {
    expect(toMonthStr(2026, 11)).toBe('2026-11');
  });

  it('handles January', () => {
    expect(toMonthStr(2025, 1)).toBe('2025-01');
  });

  it('handles December', () => {
    expect(toMonthStr(2025, 12)).toBe('2025-12');
  });
});

// ── parseMonthStr ─────────────────────────────────────────────────────────────

describe('parseMonthStr', () => {
  it('parses a valid padded month string', () => {
    expect(parseMonthStr('2026-03')).toEqual({ year: 2026, month: 3 });
  });

  it('parses December correctly', () => {
    expect(parseMonthStr('2024-12')).toEqual({ year: 2024, month: 12 });
  });

  it('parses January correctly', () => {
    expect(parseMonthStr('2025-01')).toEqual({ year: 2025, month: 1 });
  });

  it('falls back to current month for a missing separator', () => {
    expect(parseMonthStr('202603')).toEqual({ year: 2026, month: 3 });
  });

  it('falls back to current month for a non-numeric string', () => {
    expect(parseMonthStr('bad')).toEqual({ year: 2026, month: 3 });
  });

  it('falls back to current month for an empty string', () => {
    expect(parseMonthStr('')).toEqual({ year: 2026, month: 3 });
  });

  it('falls back to current month for month 0', () => {
    expect(parseMonthStr('2026-00')).toEqual({ year: 2026, month: 3 });
  });

  it('falls back to current month for month 13', () => {
    expect(parseMonthStr('2026-13')).toEqual({ year: 2026, month: 3 });
  });

  it('falls back to current month for a full ISO date string', () => {
    // parseMonthStr only accepts strict "YYYY-MM" — full dates do not match
    expect(parseMonthStr('2025-01-15')).toEqual({ year: 2026, month: 3 });
  });
});

// ── formatMonthLabel ──────────────────────────────────────────────────────────

describe('formatMonthLabel', () => {
  it('formats a mid-year month', () => {
    expect(formatMonthLabel('2026-03')).toBe('March 2026');
  });

  it('formats January', () => {
    expect(formatMonthLabel('2025-01')).toBe('January 2025');
  });

  it('formats December', () => {
    expect(formatMonthLabel('2024-12')).toBe('December 2024');
  });

  it('falls back to current month label for invalid input', () => {
    expect(formatMonthLabel('bad')).toBe('March 2026');
  });
});

// ── currentMonthStr ───────────────────────────────────────────────────────────

describe('currentMonthStr', () => {
  it('returns the current year and month as YYYY-MM', () => {
    expect(currentMonthStr()).toBe('2026-03');
  });

  it('pads single-digit months', () => {
    mockNow('2026-01-05');
    expect(currentMonthStr()).toBe('2026-01');
  });
});

// ── yearRange ─────────────────────────────────────────────────────────────────

describe('yearRange', () => {
  it('returns only the current year when no earliest date', () => {
    expect(yearRange(null)).toEqual([2026]);
  });

  it('returns only the current year when earliest is this year', () => {
    expect(yearRange('2026-01-01')).toEqual([2026]);
  });

  it('returns years descending from current to earliest', () => {
    expect(yearRange('2024-06-01')).toEqual([2026, 2025, 2024]);
  });

  it('handles earliest year equal to current year', () => {
    expect(yearRange('2026-03-01')).toEqual([2026]);
  });

  it('spans many years correctly', () => {
    const range = yearRange('2020-01-01');
    expect(range[0]).toBe(2026);
    expect(range[range.length - 1]).toBe(2020);
    expect(range).toHaveLength(7);
  });
});

// ── availableMonths ───────────────────────────────────────────────────────────

describe('availableMonths', () => {
  it('returns no months for a year before the earliest transaction', () => {
    expect(availableMonths(2023, '2024-05-10')).toEqual([]);
  });

  it('returns all 12 months for a past year', () => {
    const months = availableMonths(2025, '2025-01-01');
    expect(months).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  });

  it('excludes future months for the current year', () => {
    // Pinned to March 2026 — months 4–12 are future
    const months = availableMonths(2026, null);
    expect(months).toEqual([1, 2, 3]);
  });

  it('excludes months before the earliest in the earliest year', () => {
    const months = availableMonths(2024, '2024-06-15');
    expect(months).toEqual([6, 7, 8, 9, 10, 11, 12]);
  });

  it('applies no lower bound for a year after the earliest year', () => {
    const months = availableMonths(2025, '2024-09-01');
    expect(months).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  });

  it('combines future-month and earliest-month constraints in same year', () => {
    // Earliest is February 2026, current date is March 2026.
    // Lower bound cuts January, upper bound cuts April–December.
    const months = availableMonths(2026, '2026-02-01');
    expect(months).toEqual([2, 3]);
  });

  it('returns only a single month when earliest is same year and month as today', () => {
    const months = availableMonths(2026, '2026-03-01');
    expect(months).toEqual([3]);
  });

  it('returns an empty array when earliest is in a future month of current year', () => {
    // Edge case: data starts in April but we are only in March
    const months = availableMonths(2026, '2026-04-01');
    expect(months).toEqual([]);
  });

  it('returns all months when no earliest and year is in the past', () => {
    const months = availableMonths(2025, null);
    expect(months).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  });
});

// ── monthDateRange ────────────────────────────────────────────────────────────

describe('monthDateRange', () => {
  it('returns the first and last day of a 31-day month', () => {
    expect(monthDateRange(2026, 1)).toEqual({ from: '2026-01-01', to: '2026-01-31' });
  });

  it('returns the first and last day of a 30-day month', () => {
    expect(monthDateRange(2026, 4)).toEqual({ from: '2026-04-01', to: '2026-04-30' });
  });

  it('handles a non-leap-year February', () => {
    expect(monthDateRange(2026, 2)).toEqual({ from: '2026-02-01', to: '2026-02-28' });
  });

  it('handles a leap-year February', () => {
    expect(monthDateRange(2024, 2)).toEqual({ from: '2024-02-01', to: '2024-02-29' });
  });

  it('handles December', () => {
    expect(monthDateRange(2026, 12)).toEqual({ from: '2026-12-01', to: '2026-12-31' });
  });
});

// ── parseYearStr ──────────────────────────────────────────────────────────────

describe('parseYearStr', () => {
  it('parses a four-digit year', () => {
    expect(parseYearStr('2024')).toBe(2024);
  });

  it.each([null, '', 'abc', '20', '0000', '2024.5', '2027'])(
    'falls back to the current year for %s',
    raw => {
      expect(parseYearStr(raw)).toBe(2026);
    },
  );
});

// ── yearOptions ───────────────────────────────────────────────────────────────

describe('yearOptions', () => {
  it('matches yearRange when the selected year is in it', () => {
    expect(yearOptions('2024-05-10', 2025)).toEqual([2026, 2025, 2024]);
  });

  it('adds a selected year that predates the earliest transaction', () => {
    expect(yearOptions('2025-05-10', 2023)).toEqual([2026, 2025, 2023]);
  });

  it('offers the selected year before the earliest date is known', () => {
    expect(yearOptions(null, 2024)).toEqual([2026, 2024]);
  });
});
