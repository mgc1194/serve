// services/summary.ts — Typed fetch functions for the summary endpoints.

import type { Summary, YearSummary } from '@serve/types/global';
import { apiFetch, ApiError } from '@services/api-client';

export { ApiError };

export interface GetSummaryParams {
  household_id: number;
  /** ISO month string "YYYY-MM". When omitted, all-time totals are returned. */
  month?: string;
}

export async function getSummary(params: GetSummaryParams): Promise<Summary> {
  const query = new URLSearchParams();
  query.set('household_id', String(params.household_id));
  if (params.month != null) query.set('month', params.month);
  return apiFetch<Summary>(`/summary/?${query.toString()}`);
}

export interface GetYearSummaryParams {
  household_id: number;
  year: number;
}

export async function getYearSummary(params: GetYearSummaryParams): Promise<YearSummary> {
  const query = new URLSearchParams();
  query.set('household_id', String(params.household_id));
  query.set('year', String(params.year));
  return apiFetch<YearSummary>(`/summary/year/?${query.toString()}`);
}
