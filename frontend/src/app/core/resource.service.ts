import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError, timeout } from 'rxjs';

import { apiConfig } from './api.config';

export interface ResourceItem {
  resource_id: number;
  cloud_account_id: number;
  resource_type: string;
  resource_name: string;
  resource_identifier: string;
  region_code: string | null;
  service_name: string;
  lifecycle_state: string;
  tags_json: string | null;
  resource_metadata_json: string | null;
  public_ip_address: string | null;
  private_ip_address: string | null;
  subnet_identifier: string | null;
  subnet_type: string | null;
  network_exposure_level: string | null;
  load_balancer_visibility: string | null;
  bucket_public_access: string | null;
  db_endpoint_exposure: string | null;
  owner_tag: string | null;
  environment_tag: string | null;
  cost_center_tag: string | null;
  application_tag: string | null;
  business_unit_tag: string | null;
  canonical_resource_category: string | null;
  canonical_service_category: string | null;
  canonical_exposure_category: string | null;
  canonical_ownership_json: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResourceListResponse {
  items: ResourceItem[];
}

@Injectable({ providedIn: 'root' })
export class ResourceService {
  private readonly http = inject(HttpClient);

  listResources(cloudAccountId?: number | null): Observable<ResourceListResponse> {
    const params = new URLSearchParams();
    if (cloudAccountId !== undefined && cloudAccountId !== null) {
      params.set('cloud_account_id', cloudAccountId.toString());
    }

    const query = params.toString();
    const directUrl = `${apiConfig.directBaseUrl}/resources${query ? `?${query}` : ''}`;
    const proxyUrl = `${apiConfig.baseUrl}/resources${query ? `?${query}` : ''}`;

    return this.http.get<ResourceListResponse>(directUrl).pipe(
      timeout(8000),
      catchError((error: unknown) => {
        if (!this.shouldRetryAgainstProxy(error)) {
          return throwError(() => error);
        }

        return this.http.get<ResourceListResponse>(proxyUrl).pipe(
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
