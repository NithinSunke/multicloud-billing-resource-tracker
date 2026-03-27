PROMPT =========================================================
PROMPT Phase 12 Audit and Security Upgrade
PROMPT =========================================================

DECLARE
    v_data_type VARCHAR2(106);
    v_tmp_count NUMBER;
BEGIN
    SELECT MAX(data_type)
      INTO v_data_type
      FROM user_tab_columns
     WHERE table_name = 'MCT_AUDIT_LOGS'
       AND column_name = 'ACTION_NOTES';

    IF v_data_type IS NULL THEN
        EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs ADD (action_notes CLOB)';
        DBMS_OUTPUT.PUT_LINE('Added ACTION_NOTES as CLOB.');
    ELSIF v_data_type = 'CLOB' THEN
        DBMS_OUTPUT.PUT_LINE('ACTION_NOTES is already CLOB.');
    ELSE
        SELECT COUNT(*)
          INTO v_tmp_count
          FROM user_tab_columns
         WHERE table_name = 'MCT_AUDIT_LOGS'
           AND column_name = 'ACTION_NOTES_CLOB_TMP';

        IF v_tmp_count = 0 THEN
            EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs ADD (action_notes_clob_tmp CLOB)';
        END IF;

        EXECUTE IMMEDIATE 'UPDATE mct_audit_logs SET action_notes_clob_tmp = TO_CLOB(action_notes)';
        EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs DROP COLUMN action_notes';
        EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs RENAME COLUMN action_notes_clob_tmp TO action_notes';
        DBMS_OUTPUT.PUT_LINE('Converted ACTION_NOTES to CLOB using temp column migration.');
    END IF;
END;
/

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO v_count
      FROM user_tab_columns
     WHERE table_name = 'MCT_AUDIT_LOGS'
       AND column_name = 'ACTION_STATUS';

    IF v_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs ADD (action_status VARCHAR2(20 CHAR))';
        DBMS_OUTPUT.PUT_LINE('Added ACTION_STATUS column.');
    ELSE
        DBMS_OUTPUT.PUT_LINE('ACTION_STATUS column already exists.');
    END IF;
END;
/

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO v_count
      FROM user_tab_columns
     WHERE table_name = 'MCT_AUDIT_LOGS'
       AND column_name = 'ACTION_CONTEXT_JSON';

    IF v_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE mct_audit_logs ADD (action_context_json CLOB)';
        DBMS_OUTPUT.PUT_LINE('Added ACTION_CONTEXT_JSON column.');
    ELSE
        DBMS_OUTPUT.PUT_LINE('ACTION_CONTEXT_JSON column already exists.');
    END IF;
END;
/

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO v_count
      FROM user_constraints
     WHERE table_name = 'MCT_AUDIT_LOGS'
       AND constraint_name = 'CK_MCT_AUDIT_LOGS_STATUS';

    IF v_count = 0 THEN
        EXECUTE IMMEDIATE q'[
            ALTER TABLE mct_audit_logs
                ADD CONSTRAINT ck_mct_audit_logs_status
                    CHECK (action_status IN ('SUCCESS', 'FAILED', 'PARTIAL', 'INFO'))
        ]';
        DBMS_OUTPUT.PUT_LINE('Added CK_MCT_AUDIT_LOGS_STATUS constraint.');
    ELSE
        DBMS_OUTPUT.PUT_LINE('CK_MCT_AUDIT_LOGS_STATUS already exists.');
    END IF;
END;
/

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO v_count
      FROM user_indexes
     WHERE index_name = 'IDX_MCT_AUDIT_LOGS_ENTITY_ACTION';

    IF v_count = 0 THEN
        EXECUTE IMMEDIATE '
            CREATE INDEX idx_mct_audit_logs_entity_action
                ON mct_audit_logs (entity_name, action_name, action_at)
        ';
        DBMS_OUTPUT.PUT_LINE('Created IDX_MCT_AUDIT_LOGS_ENTITY_ACTION.');
    ELSE
        DBMS_OUTPUT.PUT_LINE('IDX_MCT_AUDIT_LOGS_ENTITY_ACTION already exists.');
    END IF;
END;
/

DECLARE
    v_count NUMBER;
BEGIN
    SELECT COUNT(*)
      INTO v_count
      FROM user_indexes
     WHERE index_name = 'IDX_MCT_AUDIT_LOGS_ACTOR';

    IF v_count = 0 THEN
        EXECUTE IMMEDIATE '
            CREATE INDEX idx_mct_audit_logs_actor
                ON mct_audit_logs (action_by, action_at)
        ';
        DBMS_OUTPUT.PUT_LINE('Created IDX_MCT_AUDIT_LOGS_ACTOR.');
    ELSE
        DBMS_OUTPUT.PUT_LINE('IDX_MCT_AUDIT_LOGS_ACTOR already exists.');
    END IF;
END;
/

PROMPT Audit log upgrade completed.
