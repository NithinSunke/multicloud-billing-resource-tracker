DECLARE
    l_column_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO l_column_count
      FROM user_tab_cols
     WHERE table_name = 'MCT_CLOUD_ACCOUNTS'
       AND column_name = 'CREDENTIALS_ENCRYPTED';

    IF l_column_count = 0 THEN
        EXECUTE IMMEDIATE q'[
            ALTER TABLE mct_cloud_accounts
                ADD (
                    credentials_encrypted CLOB,
                    credentials_algorithm VARCHAR2(30 CHAR) DEFAULT 'FERNET' NOT NULL
                )
        ]';
    END IF;
END;
/

UPDATE mct_cloud_accounts
SET credentials_encrypted = NVL(credentials_encrypted, credentials_ref),
    credentials_algorithm = NVL(credentials_algorithm, 'FERNET')
WHERE credentials_encrypted IS NULL
   OR credentials_algorithm IS NULL;

COMMIT;

DECLARE
    l_nullable VARCHAR2(1);
BEGIN
    SELECT nullable
      INTO l_nullable
      FROM user_tab_cols
     WHERE table_name = 'MCT_CLOUD_ACCOUNTS'
       AND column_name = 'CREDENTIALS_ENCRYPTED';

    IF l_nullable = 'Y' THEN
        EXECUTE IMMEDIATE q'[
            ALTER TABLE mct_cloud_accounts
                MODIFY (credentials_encrypted NOT NULL)
        ]';
    END IF;
END;
/

DECLARE
    l_index_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO l_index_count
      FROM user_indexes
     WHERE index_name = 'IDX_MCT_CLOUD_ACCOUNTS_USER_PROVIDER';

    IF l_index_count = 0 THEN
        EXECUTE IMMEDIATE q'[
            CREATE INDEX idx_mct_cloud_accounts_user_provider
                ON mct_cloud_accounts (user_id, cloud_provider, status)
        ]';
    END IF;
END;
/
