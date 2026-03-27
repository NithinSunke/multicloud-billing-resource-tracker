PROMPT ============================================================
PROMPT Phase 4 Validation - Cloud Account Management
PROMPT ============================================================
PROMPT Run the Phase 4 API calls first, then execute this SQL to verify
PROMPT database persistence and credential encryption.

PROMPT ===== Validation 1: Cloud Account Rows =====
SELECT
    cloud_account_id,
    user_id,
    cloud_provider,
    account_name,
    account_identifier,
    tenant_identifier,
    region_code,
    credentials_ref,
    credentials_algorithm,
    status,
    created_at,
    updated_at
FROM mct_cloud_accounts
ORDER BY updated_at DESC, cloud_account_id DESC;

PROMPT ===== Validation 2: Encryption Check =====
SELECT
    cloud_account_id,
    account_identifier,
    credentials_algorithm,
    DBMS_LOB.GETLENGTH(credentials_encrypted) AS encrypted_length,
    CASE
        WHEN credentials_encrypted IS NULL THEN 'MISSING'
        WHEN credentials_ref IS NOT NULL AND credentials_encrypted = credentials_ref THEN 'NOT_ENCRYPTED'
        WHEN LOWER(credentials_encrypted) LIKE '%access_key%' THEN 'CHECK_REQUIRED'
        WHEN LOWER(credentials_encrypted) LIKE '%secret%' THEN 'CHECK_REQUIRED'
        WHEN LOWER(credentials_encrypted) LIKE '%client_secret%' THEN 'CHECK_REQUIRED'
        WHEN LOWER(credentials_encrypted) LIKE '%private_key%' THEN 'CHECK_REQUIRED'
        ELSE 'ENCRYPTED'
    END AS encryption_status
FROM mct_cloud_accounts
ORDER BY cloud_account_id;

PROMPT ===== Validation 3: Audit Log Entries =====
SELECT
    audit_id,
    entity_name,
    entity_key,
    action_name,
    action_by,
    action_at
FROM mct_audit_logs
WHERE entity_name = 'MCT_CLOUD_ACCOUNTS'
ORDER BY audit_id DESC;

PROMPT ===== Validation 4: Provider Coverage =====
SELECT
    cloud_provider,
    COUNT(*) AS account_count
FROM mct_cloud_accounts
GROUP BY cloud_provider
ORDER BY cloud_provider;
