import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError, timeout } from 'rxjs';

import { apiConfig } from './api.config';

export interface MonthlyCostSummaryRow {
  cloud_provider: string;
  account_name: string;
  service_name: string;
  canonical_service_category: string | null;
  currency_code: string;
  total_monthly_cost: number;
  total_usage_quantity: number;
}

export interface MonthlyCostSummaryResponse {
  items: MonthlyCostSummaryRow[];
}

@Injectable({ providedIn: 'root' })
export class CostDataService {
  private readonly http = inject(HttpClient);

  getMonthlySummary(monthStart: string, cloudAccountId?: number | null): Observable<MonthlyCostSummaryResponse> {
    const params = new URLSearchParams({ month_start: monthStart });
    if (cloudAccountId !== undefined && cloudAccountId !== null) {
      params.set('cloud_account_id', cloudAccountId.toString());
    }

    const directUrl = `${apiConfig.directBaseUrl}/cost-data/monthly-summary?${params.toString()}`;
    const proxyUrl = `${apiConfig.baseUrl}/cost-data/monthly-summary?${params.toString()}`;

    return this.http.get<MonthlyCostSummaryResponse>(directUrl).pipe(
      timeout(8000),
      catchError((error: unknown) => {
        if (!this.shouldRetryAgainstProxy(error)) {
          return throwError(() => error);
        }

        return this.http.get<MonthlyCostSummaryResponse>(proxyUrl).pipe(
          timeout(8000)
        );
      })
    );
  }

  private shouldRetryAgainstProxy(error: unknown): boolean {
    if (typeof error === 'object' && error !== null && 'name' in error && error.name === 'TimeoutError') {
      return true;
    }

    const httpError = error as HttpErrorResponse;
    return httpError.status === 0 || httpError.status === 404 || httpError.status === 502 || httpError.status === 504;
  }
}
