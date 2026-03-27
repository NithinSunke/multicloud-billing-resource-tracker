import { CommonModule } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnDestroy, inject } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { Subscription, finalize, interval, startWith, switchMap } from 'rxjs';

import { AuthService } from '../../core/auth.service';
import {
  CloudAccount,
  CloudAccountPayload,
  CloudAccountService,
  CloudProvider,
  CostDiscoveryResponse,
  CredentialRotationResponse,
  DiscoveryJobEnqueueResponse,
  DiscoveryJobStatusResponse,
} from '../../core/cloud-account.service';

interface ProviderCredentialField {
  key: string;
  label: string;
  placeholder: string;
  type: 'text' | 'password';
  required: boolean;
}

interface ProviderAccountConfig {
  accountIdentifierLabel: string;
  accountIdentifierPlaceholder: string;
  tenantLabel: string;
  tenantPlaceholder: string;
  tenantRequired: boolean;
  regionLabel: string;
  regionPlaceholder: string;
  credentialsRefPlaceholder: string;
  helperText: string;
  credentials: [ProviderCredentialField, ProviderCredentialField];
}

@Component({
  selector: 'app-accounts-page',
  standalone: true,
  imports: [
    CommonModule,
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
  ],
  templateUrl: './accounts-page.component.html',
  styleUrl: './accounts-page.component.css'
})
export class AccountsPageComponent implements OnDestroy {
  private readonly fb = inject(FormBuilder);
  readonly authService = inject(AuthService);
  private readonly cloudAccountService = inject(CloudAccountService);

  readonly providerOptions: CloudProvider[] = ['AWS', 'AZURE', 'GCP', 'OCI'];
  readonly providerConfigs: Record<CloudProvider, ProviderAccountConfig> = {
    AWS: {
      accountIdentifierLabel: 'AWS Account ID',
      accountIdentifierPlaceholder: '123456789012',
      tenantLabel: 'IAM Role ARN / External ID',
      tenantPlaceholder: 'Optional cross-account role or external id',
      tenantRequired: false,
      regionLabel: 'Default Region',
      regionPlaceholder: 'us-east-1',
      credentialsRefPlaceholder: 'vault/aws-prod',
      helperText: 'Use access key credentials for direct API onboarding or keep a vault reference for your rotation policy.',
      credentials: [
        {
          key: 'access_key_id',
          label: 'Access Key ID',
          placeholder: 'AKIA...',
          type: 'text',
          required: true,
        },
        {
          key: 'secret_access_key',
          label: 'Secret Access Key',
          placeholder: 'AWS secret access key',
          type: 'password',
          required: true,
        },
      ],
    },
    AZURE: {
      accountIdentifierLabel: 'Subscription ID',
      accountIdentifierPlaceholder: '00000000-0000-0000-0000-000000000000',
      tenantLabel: 'Tenant ID',
      tenantPlaceholder: 'Microsoft Entra tenant id',
      tenantRequired: true,
      regionLabel: 'Primary Region',
      regionPlaceholder: 'eastus',
      credentialsRefPlaceholder: 'vault/azure-prod',
      helperText: 'Azure onboarding uses a service principal with subscription id, tenant id, client id, and client secret value.',
      credentials: [
        {
          key: 'client_id',
          label: 'Client ID',
          placeholder: 'Azure app registration client id',
          type: 'text',
          required: true,
        },
        {
          key: 'client_secret',
          label: 'Client Secret',
          placeholder: 'Azure client secret value',
          type: 'password',
          required: true,
        },
      ],
    },
    GCP: {
      accountIdentifierLabel: 'Project ID',
      accountIdentifierPlaceholder: 'my-gcp-project-id',
      tenantLabel: 'Service Account Email',
      tenantPlaceholder: 'service-account@project.iam.gserviceaccount.com',
      tenantRequired: true,
      regionLabel: 'Primary Region',
      regionPlaceholder: 'us-central1',
      credentialsRefPlaceholder: 'vault/gcp-prod',
      helperText: 'GCP onboarding works best with a service account identity and the private key material from the service account JSON.',
      credentials: [
        {
          key: 'private_key_id',
          label: 'Private Key ID',
          placeholder: 'Key id from service account JSON',
          type: 'text',
          required: true,
        },
        {
          key: 'private_key',
          label: 'Private Key',
          placeholder: 'Paste the service account private key',
          type: 'password',
          required: true,
        },
      ],
    },
    OCI: {
      accountIdentifierLabel: 'Tenancy OCID',
      accountIdentifierPlaceholder: 'ocid1.tenancy.oc1..example',
      tenantLabel: 'User OCID',
      tenantPlaceholder: 'ocid1.user.oc1..example',
      tenantRequired: true,
      regionLabel: 'Home Region',
      regionPlaceholder: 'ap-mumbai-1',
      credentialsRefPlaceholder: 'vault/oci-prod',
      helperText: 'OCI requires tenancy and user OCIDs plus API key material. Store the fingerprint and private key for encrypted retrieval.',
      credentials: [
        {
          key: 'fingerprint',
          label: 'API Key Fingerprint',
          placeholder: '12:34:56:78:90:ab:cd:ef',
          type: 'text',
          required: true,
        },
        {
          key: 'private_key',
          label: 'Private Key',
          placeholder: 'Paste the OCI private key',
          type: 'text',
          required: true,
        },
      ],
    },
  };

  readonly accountForm = this.fb.nonNullable.group({
    cloud_provider: ['AWS' as CloudProvider, [Validators.required]],
    account_name: ['', [Validators.required, Validators.minLength(2)]],
    account_identifier: ['', [Validators.required, Validators.minLength(2)]],
    tenant_identifier: [''],
    region_code: [''],
    credentials_ref: [''],
    credential_one: ['', [Validators.required]],
    credential_two: ['', [Validators.required]],
  });

  cloudAccounts: CloudAccount[] = [];
  discoveryStatuses: Record<number, DiscoveryJobStatusResponse> = {};
  accountErrorMessage = '';
  accountSuccessMessage = '';
  isLoadingAccounts = false;
  isSavingAccount = false;
  editingAccountId: number | null = null;
  deletingAccountId: number | null = null;
  syncingCostAccountId: number | null = null;
  isRotatingEncryption = false;
  private readonly discoveryPollers = new Map<number, Subscription>();

  constructor() {
    this.applyProviderConfiguration(this.accountForm.controls.cloud_provider.value);
    this.accountForm.controls.cloud_provider.valueChanges.subscribe((provider) => {
      this.applyProviderConfiguration(provider);
    });
    this.loadAccounts();
  }

  ngOnDestroy(): void {
    this.discoveryPollers.forEach((subscription) => subscription.unsubscribe());
    this.discoveryPollers.clear();
  }

  get isEditingAccount(): boolean {
    return this.editingAccountId !== null;
  }

  get activeProviderConfig(): ProviderAccountConfig {
    return this.providerConfigs[this.accountForm.controls.cloud_provider.value];
  }

  get coverageLabel(): string {
    if (this.cloudAccounts.length === 0) {
      return 'No providers linked yet';
    }

    return Array.from(new Set(this.cloudAccounts.map((account) => account.cloud_provider))).join(', ');
  }

  loadAccounts(): void {
    this.isLoadingAccounts = true;
    this.accountErrorMessage = '';

    this.cloudAccountService.listAccounts().subscribe({
      next: (response) => {
        this.cloudAccounts = response.items;
        this.seedDiscoveryStatuses(response.items);
        this.resumeDiscoveryPolling();
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to load cloud accounts right now.'
        );
      },
      complete: () => {
        this.isLoadingAccounts = false;
      }
    });
  }

  submitAccount(): void {
    if (this.accountForm.invalid) {
      this.accountForm.markAllAsTouched();
      return;
    }

    this.isSavingAccount = true;
    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    const payload = this.buildPayload();
    const request$ = this.isEditingAccount && this.editingAccountId !== null
      ? this.cloudAccountService.updateAccount(this.editingAccountId, payload)
      : this.cloudAccountService.createAccount(payload);

    request$.subscribe({
      next: (account) => {
        this.accountSuccessMessage = this.isEditingAccount
          ? `Updated ${account.account_name} successfully.`
          : `Added ${account.account_name} successfully.`;
        this.resetForm();
        this.loadAccounts();
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to save cloud account.'
        );
        this.isSavingAccount = false;
      },
      complete: () => {
        this.isSavingAccount = false;
      }
    });
  }

  startEdit(account: CloudAccount): void {
    this.editingAccountId = account.cloud_account_id;
    this.accountSuccessMessage = '';
    this.accountErrorMessage = '';
    this.accountForm.setValue({
      cloud_provider: account.cloud_provider,
      account_name: account.account_name,
      account_identifier: account.account_identifier,
      tenant_identifier: account.tenant_identifier ?? '',
      region_code: account.region_code ?? '',
      credentials_ref: account.credentials_ref ?? '',
      credential_one: '',
      credential_two: '',
    });
  }

  cancelEdit(): void {
    this.resetForm();
  }

  deleteAccount(account: CloudAccount): void {
    this.deletingAccountId = account.cloud_account_id;
    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    this.cloudAccountService.deleteAccount(account.cloud_account_id).subscribe({
      next: () => {
        this.accountSuccessMessage = `Deleted ${account.account_name}.`;
        this.loadAccounts();
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to delete cloud account.'
        );
      },
      complete: () => {
        this.deletingAccountId = null;
      }
    });
  }

  rotateEncryption(): void {
    this.isRotatingEncryption = true;
    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    this.cloudAccountService.rotateEncryption().pipe(
      finalize(() => {
        this.isRotatingEncryption = false;
      })
    ).subscribe({
      next: (response: CredentialRotationResponse) => {
        const errorSummary = response.errors.length > 0 ? ` ${response.errors[0]}` : '';
        this.accountSuccessMessage =
          `${response.message}. Rotated ${response.rotated_count}, skipped ${response.skipped_count}, failed ${response.failed_count}. ${response.target_algorithm}.${errorSummary}`.trim();
        this.loadAccounts();
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to rotate encrypted credentials right now.'
        );
      }
    });
  }

  discoverAccount(account: CloudAccount): void {
    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    const existingStatus = this.discoveryStatuses[account.cloud_account_id];
    if (
      existingStatus &&
      this.isLiveJobStatus(existingStatus.ui_status) &&
      existingStatus.job_request_id
    ) {
      this.accountSuccessMessage = `${account.account_name}: resumed tracking for the active discovery job.`;
      this.startPolling(account.cloud_account_id, existingStatus.job_request_id);
      return;
    }

    this.cloudAccountService.discoverResources(account.cloud_account_id).subscribe({
      next: (response: DiscoveryJobEnqueueResponse) => {
        this.applyQueuedJobResponse(response);
        this.startPolling(account.cloud_account_id, response.job_request_id);
        this.accountSuccessMessage = response.accepted
          ? `${account.account_name}: discovery queued successfully.`
          : `${account.account_name}: discovery was already in progress, resumed status tracking.`;
      },
      error: (error: unknown) => {
        const message = this.resolveErrorMessage(
          error as HttpErrorResponse,
          'Unable to run resource discovery.'
        );
        this.accountErrorMessage = message;
      }
    });
  }

  syncCostData(account: CloudAccount): void {
    this.syncingCostAccountId = account.cloud_account_id;
    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    this.cloudAccountService.syncCostData(account.cloud_account_id).pipe(
      finalize(() => {
        this.syncingCostAccountId = null;
      })
    ).subscribe({
      next: (response: CostDiscoveryResponse) => {
        this.accountSuccessMessage =
          `${account.account_name}: cost sync completed. Inserted ${response.inserted_count} rows for ${response.billing_period_start} to ${response.billing_period_end}.`;
        this.loadAccounts();
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to sync cost data right now.'
        );
      }
    });
  }

  cancelDiscovery(account: CloudAccount): void {
    const status = this.currentDiscoveryStatus(account);
    if (!status?.job_request_id) {
      return;
    }

    this.accountErrorMessage = '';
    this.accountSuccessMessage = '';

    this.cloudAccountService.cancelJob(status.job_request_id).subscribe({
      next: (response: DiscoveryJobStatusResponse) => {
        this.discoveryStatuses[account.cloud_account_id] = response;
        this.patchCloudAccountDiscoverySummary(account.cloud_account_id, {
          latest_discovery_job_id: response.job_request_id,
          latest_discovery_db_status: response.db_status,
          latest_discovery_ui_status: response.ui_status,
          latest_discovery_progress: response.progress_percent,
          latest_discovery_message: response.message ?? response.current_step ?? null,
          latest_discovery_started_at: response.started_at ?? null,
          latest_discovery_completed_at: response.completed_at ?? null,
          last_successful_sync_at: response.last_successful_sync_at ?? null,
        });
        this.stopPolling(account.cloud_account_id);
        this.accountSuccessMessage = `${account.account_name}: discovery cancelled.`;
      },
      error: (error: HttpErrorResponse) => {
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to cancel the discovery job.'
        );
      }
    });
  }

  currentDiscoveryStatus(account: CloudAccount): DiscoveryJobStatusResponse | null {
    return this.discoveryStatuses[account.cloud_account_id] ?? null;
  }

  isDiscovering(account: CloudAccount): boolean {
    const status = this.currentDiscoveryStatus(account);
    return !!status && this.isLiveJobStatus(status.ui_status);
  }

  isSyncingCost(account: CloudAccount): boolean {
    return this.syncingCostAccountId === account.cloud_account_id;
  }

  formatUiStatus(status: string | null | undefined): string {
    return (status ?? 'Not Started').replace(/_/g, ' ');
  }

  trackByLogIndex(index: number): number {
    return index;
  }

  trackByCloudAccountId(_index: number, account: CloudAccount): number {
    return account.cloud_account_id;
  }

  private buildPayload(): CloudAccountPayload {
    const value = this.accountForm.getRawValue();
    const providerConfig = this.providerConfigs[value.cloud_provider];
    const credentials: Record<string, string> = {};
    const credentialValues = [value.credential_one.trim(), value.credential_two.trim()];

    providerConfig.credentials.forEach((field, index) => {
      credentials[field.key] = credentialValues[index];
    });

    return {
      cloud_provider: value.cloud_provider,
      account_name: value.account_name.trim(),
      account_identifier: value.account_identifier.trim(),
      tenant_identifier: value.tenant_identifier.trim() || null,
      region_code: value.region_code.trim() || null,
      credentials_ref: value.credentials_ref.trim() || null,
      credentials,
      status: 'ACTIVE',
    };
  }

  private resetForm(): void {
    this.editingAccountId = null;
    this.accountForm.reset({
      cloud_provider: 'AWS',
      account_name: '',
      account_identifier: '',
      tenant_identifier: '',
      region_code: '',
      credentials_ref: '',
      credential_one: '',
      credential_two: '',
    });
  }

  private resolveErrorMessage(error: HttpErrorResponse, fallback: string): string {
    if (typeof error.error?.detail === 'string' && error.error.detail.trim()) {
      return error.error.detail;
    }

    if (typeof error.message === 'string' && error.message.trim()) {
      return error.message;
    }

    return fallback;
  }

  private applyProviderConfiguration(provider: CloudProvider): void {
    const config = this.providerConfigs[provider];
    const tenantControl = this.accountForm.controls.tenant_identifier;

    if (config.tenantRequired) {
      tenantControl.setValidators([Validators.required, Validators.minLength(2)]);
    } else {
      tenantControl.clearValidators();
    }
    tenantControl.updateValueAndValidity({ emitEvent: false });
  }

  private seedDiscoveryStatuses(accounts: CloudAccount[]): void {
    const nextStatuses: Record<number, DiscoveryJobStatusResponse> = {};
    accounts.forEach((account) => {
      if (!account.latest_discovery_job_id) {
        return;
      }
      nextStatuses[account.cloud_account_id] = {
        job_request_id: account.latest_discovery_job_id,
        cloud_account_id: account.cloud_account_id,
        request_type: 'DISCOVERY',
        db_status: account.latest_discovery_db_status ?? 'PENDING',
        ui_status: account.latest_discovery_ui_status ?? 'QUEUED',
        progress_percent: account.latest_discovery_progress ?? 0,
        current_step: account.latest_discovery_message,
        message: account.latest_discovery_message,
        run_id: null,
        resource_count: 0,
        logs: [],
        errors: [],
        partial_failures: [],
        started_at: account.latest_discovery_started_at,
        completed_at: account.latest_discovery_completed_at,
        last_successful_sync_at: account.last_successful_sync_at,
      };
    });
    this.discoveryStatuses = nextStatuses;
  }

  private resumeDiscoveryPolling(): void {
    this.cloudAccounts.forEach((account) => {
      if (
        account.latest_discovery_job_id &&
        account.latest_discovery_ui_status &&
        this.isLiveJobStatus(account.latest_discovery_ui_status)
      ) {
        this.startPolling(account.cloud_account_id, account.latest_discovery_job_id);
      }
    });
  }

  private applyQueuedJobResponse(response: DiscoveryJobEnqueueResponse): void {
    const existing = this.discoveryStatuses[response.cloud_account_id];
    this.discoveryStatuses[response.cloud_account_id] = {
      job_request_id: response.job_request_id,
      cloud_account_id: response.cloud_account_id,
      request_type: response.request_type,
      db_status: response.db_status,
      ui_status: response.ui_status,
      progress_percent: response.progress_percent,
      current_step: response.current_step ?? response.message,
      message: response.message,
      run_id: response.run_id ?? existing?.run_id ?? null,
      resource_count: response.resource_count,
      logs: existing?.logs ?? [],
      errors: existing?.errors ?? [],
      partial_failures: existing?.partial_failures ?? [],
      started_at: response.started_at ?? existing?.started_at ?? null,
      completed_at: response.completed_at ?? existing?.completed_at ?? null,
      last_successful_sync_at: response.last_successful_sync_at ?? existing?.last_successful_sync_at ?? null,
    };
    this.patchCloudAccountDiscoverySummary(response.cloud_account_id, {
      latest_discovery_job_id: response.job_request_id,
      latest_discovery_db_status: response.db_status,
      latest_discovery_ui_status: response.ui_status,
      latest_discovery_progress: response.progress_percent,
      latest_discovery_message: response.current_step ?? response.message,
      latest_discovery_started_at: response.started_at ?? null,
      latest_discovery_completed_at: response.completed_at ?? null,
      last_successful_sync_at: response.last_successful_sync_at ?? null,
    });
  }

  private startPolling(cloudAccountId: number, jobRequestId: number): void {
    this.stopPolling(cloudAccountId);

    const subscription = interval(3000).pipe(
      startWith(0),
      switchMap(() => this.cloudAccountService.getJobStatus(jobRequestId))
    ).subscribe({
      next: (status) => {
        this.discoveryStatuses[cloudAccountId] = status;
        this.patchCloudAccountDiscoverySummary(cloudAccountId, {
          latest_discovery_job_id: status.job_request_id,
          latest_discovery_db_status: status.db_status,
          latest_discovery_ui_status: status.ui_status,
          latest_discovery_progress: status.progress_percent,
          latest_discovery_message: status.message ?? status.current_step ?? null,
          latest_discovery_started_at: status.started_at ?? null,
          latest_discovery_completed_at: status.completed_at ?? null,
          last_successful_sync_at: status.last_successful_sync_at ?? null,
        });
        if (!this.isLiveJobStatus(status.ui_status)) {
          this.stopPolling(cloudAccountId);
          this.publishDiscoveryCompletionMessage(cloudAccountId, status);
        }
      },
      error: (error: HttpErrorResponse) => {
        this.stopPolling(cloudAccountId);
        this.accountErrorMessage = this.resolveErrorMessage(
          error,
          'Unable to refresh discovery job status.'
        );
      }
    });

    this.discoveryPollers.set(cloudAccountId, subscription);
  }

  private stopPolling(cloudAccountId: number): void {
    const subscription = this.discoveryPollers.get(cloudAccountId);
    if (subscription) {
      subscription.unsubscribe();
      this.discoveryPollers.delete(cloudAccountId);
    }
  }

  private publishDiscoveryCompletionMessage(
    cloudAccountId: number,
    status: DiscoveryJobStatusResponse
  ): void {
    const account = this.cloudAccounts.find((item) => item.cloud_account_id === cloudAccountId);
    if (!account) {
      return;
    }

    if (status.ui_status === 'FAILED') {
      this.accountErrorMessage = `${account.account_name}: ${status.message ?? 'discovery failed.'}`;
      return;
    }

    if (status.ui_status === 'CANCELLED') {
      this.accountSuccessMessage = `${account.account_name}: discovery cancelled.`;
      return;
    }

    if (status.ui_status === 'PARTIAL_SUCCESS') {
      this.accountSuccessMessage =
        `${account.account_name}: ${status.resource_count} resources discovered with partial regional failures.`;
      return;
    }

    this.accountSuccessMessage =
      `${account.account_name}: discovery completed with ${status.resource_count} resources.`;
  }

  private patchCloudAccountDiscoverySummary(
    cloudAccountId: number,
    summary: Partial<CloudAccount>
  ): void {
    this.cloudAccounts = this.cloudAccounts.map((account) =>
      account.cloud_account_id === cloudAccountId
        ? {
            ...account,
            ...summary,
          }
        : account
    );
  }

  private isLiveJobStatus(status: string | null | undefined): boolean {
    return status === 'QUEUED' || status === 'RUNNING';
  }
}
