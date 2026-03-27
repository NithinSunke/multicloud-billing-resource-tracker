import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { apiConfig } from './api.config';

export type CloudProvider = 'AWS' | 'AZURE' | 'GCP' | 'OCI';

export interface CloudAccountCredentials {
  [key: string]: string;
}

export interface CloudAccountPayload {
  cloud_provider: CloudProvider;
  account_name: string;
  account_identifier: string;
  tenant_identifier?: string | null;
  region_code?: string | null;
  credentials_ref?: string | null;
  credentials: CloudAccountCredentials;
  status?: 'ACTIVE' | 'INACTIVE' | 'ERROR';
}

export interface CloudAccount {
  cloud_account_id: number;
  user_id: number;
  cloud_provider: CloudProvider;
  account_name: string;
  account_identifier: string;
  tenant_identifier: string | null;
  region_code: string | null;
  credentials_ref: string | null;
  credentials_algorithm: string;
  status: 'ACTIVE' | 'INACTIVE' | 'ERROR';
  latest_discovery_job_id: number | null;
  latest_discovery_db_status: string | null;
  latest_discovery_ui_status: string | null;
  latest_discovery_progress: number | null;
  latest_discovery_message: string | null;
  latest_discovery_started_at: string | null;
  latest_discovery_completed_at: string | null;
  last_successful_sync_at: string | null;
  last_discovery_run_status: string | null;
  created_at: string;
  updated_at: string;
}

export interface CloudAccountListResponse {
  items: CloudAccount[];
}

export interface DiscoveryJobEnqueueResponse {
  accepted: boolean;
  message: string;
  job_request_id: number;
  cloud_account_id: number;
  request_type: 'DISCOVERY';
  db_status: string;
  ui_status: string;
  progress_percent: number;
  current_step?: string | null;
  run_id?: number | null;
  resource_count: number;
  started_at?: string | null;
  completed_at?: string | null;
  last_successful_sync_at?: string | null;
}

export interface JobLogEntry {
  timestamp: string;
  level: string;
  message: string;
}

export interface PartialFailure {
  scope_type: string;
  scope_name: string;
  status: string;
  message: string;
}

export interface DiscoveryJobStatusResponse {
  job_request_id: number;
  cloud_account_id: number;
  request_type: string;
  db_status: string;
  ui_status: string;
  progress_percent: number;
  current_step?: string | null;
  message?: string | null;
  run_id?: number | null;
  resource_count: number;
  logs: JobLogEntry[];
  errors: string[];
  partial_failures: PartialFailure[];
  started_at?: string | null;
  completed_at?: string | null;
  last_successful_sync_at?: string | null;
}

export interface CredentialRotationResponse {
  message: string;
  rotated_count: number;
  skipped_count: number;
  failed_count: number;
  target_algorithm: string;
  errors: string[];
}

export interface CostDiscoveryResponse {
  message: string;
  inserted_count: number;
  total_cost: number;
  billing_period_start: string;
  billing_period_end: string;
}

@Injectable({ providedIn: 'root' })
export class CloudAccountService {
  private readonly http = inject(HttpClient);

  listAccounts(): Observable<CloudAccountListResponse> {
    return this.http.get<CloudAccountListResponse>(`${apiConfig.baseUrl}/cloud-accounts`);
  }

  createAccount(payload: CloudAccountPayload): Observable<CloudAccount> {
    return this.http.post<CloudAccount>(`${apiConfig.baseUrl}/cloud-accounts`, payload);
  }

  updateAccount(cloudAccountId: number, payload: CloudAccountPayload): Observable<CloudAccount> {
    return this.http.put<CloudAccount>(`${apiConfig.baseUrl}/cloud-accounts/${cloudAccountId}`, payload);
  }

  deleteAccount(cloudAccountId: number): Observable<void> {
    return this.http.delete<void>(`${apiConfig.baseUrl}/cloud-accounts/${cloudAccountId}`);
  }

  discoverResources(cloudAccountId: number): Observable<DiscoveryJobEnqueueResponse> {
    return this.http.post<DiscoveryJobEnqueueResponse>(
      `${apiConfig.baseUrl}/cloud-accounts/${cloudAccountId}/discover`,
      {}
    );
  }

  syncCostData(cloudAccountId: number): Observable<CostDiscoveryResponse> {
    return this.http.post<CostDiscoveryResponse>(
      `${apiConfig.baseUrl}/cloud-accounts/${cloudAccountId}/cost/discover`,
      {}
    );
  }

  getJobStatus(jobRequestId: number): Observable<DiscoveryJobStatusResponse> {
    return this.http.get<DiscoveryJobStatusResponse>(
      `${apiConfig.baseUrl}/job-requests/${jobRequestId}`
    );
  }

  cancelJob(jobRequestId: number): Observable<DiscoveryJobStatusResponse> {
    return this.http.post<DiscoveryJobStatusResponse>(
      `${apiConfig.baseUrl}/job-requests/${jobRequestId}/cancel`,
      {}
    );
  }

  rotateEncryption(): Observable<CredentialRotationResponse> {
    return this.http.post<CredentialRotationResponse>(
      `${apiConfig.baseUrl}/cloud-accounts/rotate-encryption`,
      {}
    );
  }
}
