CREATE OR REPLACE PACKAGE mct_auth_pkg AS
    PROCEDURE create_user(
        p_email         IN VARCHAR2,
        p_full_name     IN VARCHAR2,
        p_password_hash IN VARCHAR2,
        p_created_by    IN VARCHAR2
    );

    FUNCTION get_user_by_email(
        p_email IN VARCHAR2
    ) RETURN SYS_REFCURSOR;
END mct_auth_pkg;
/

CREATE OR REPLACE PACKAGE BODY mct_auth_pkg AS
    PROCEDURE create_user(
        p_email         IN VARCHAR2,
        p_full_name     IN VARCHAR2,
        p_password_hash IN VARCHAR2,
        p_created_by    IN VARCHAR2
    ) AS
    BEGIN
        INSERT INTO mct_users (
            email,
            full_name,
            password_hash,
            is_active
        ) VALUES (
            LOWER(TRIM(p_email)),
            TRIM(p_full_name),
            p_password_hash,
            'Y'
        );

        INSERT INTO mct_audit_logs (
            entity_name,
            entity_key,
            action_name,
            action_by,
            action_notes
        ) VALUES (
            'MCT_USERS',
            LOWER(TRIM(p_email)),
            'CREATE_USER',
            p_created_by,
            'Initial user bootstrap'
        );
    END create_user;

    FUNCTION get_user_by_email(
        p_email IN VARCHAR2
    ) RETURN SYS_REFCURSOR AS
        l_cursor SYS_REFCURSOR;
    BEGIN
        OPEN l_cursor FOR
            SELECT
                user_id,
                email,
                full_name,
                password_hash,
                is_active,
                created_at
            FROM mct_users
            WHERE email = LOWER(TRIM(p_email));

        RETURN l_cursor;
    END get_user_by_email;
END mct_auth_pkg;
/
