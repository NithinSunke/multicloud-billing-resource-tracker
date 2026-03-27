CREATE OR REPLACE PACKAGE mct_cost_pkg AS
    PROCEDURE insert_cost_data(
        p_cloud_account_id            IN NUMBER,
        p_resource_id                 IN NUMBER,
        p_billing_period_start        IN DATE,
        p_billing_period_end          IN DATE,
        p_usage_date                  IN DATE,
        p_service_name                IN VARCHAR2,
        p_cost_category               IN VARCHAR2,
        p_currency_code               IN VARCHAR2,
        p_usage_quantity              IN NUMBER,
        p_usage_unit                  IN VARCHAR2,
        p_cost_amount                 IN NUMBER,
        p_canonical_service_category  IN VARCHAR2,
        p_canonical_pricing_model     IN VARCHAR2,
        p_canonical_unit_family       IN VARCHAR2,
        p_canonical_dimension_json    IN CLOB,
        p_raw_payload                 IN CLOB
    );

    PROCEDURE aggregate_monthly_cost(
        p_month_start IN DATE,
        p_result      OUT SYS_REFCURSOR
    );

    PROCEDURE cleanup_old_data(
        p_retain_months IN NUMBER DEFAULT 12
    );
END mct_cost_pkg;
/

CREATE OR REPLACE PACKAGE BODY mct_cost_pkg AS
    PROCEDURE insert_cost_data(
        p_cloud_account_id            IN NUMBER,
        p_resource_id                 IN NUMBER,
        p_billing_period_start        IN DATE,
        p_billing_period_end          IN DATE,
        p_usage_date                  IN DATE,
        p_service_name                IN VARCHAR2,
        p_cost_category               IN VARCHAR2,
        p_currency_code               IN VARCHAR2,
        p_usage_quantity              IN NUMBER,
        p_usage_unit                  IN VARCHAR2,
        p_cost_amount                 IN NUMBER,
        p_canonical_service_category  IN VARCHAR2,
        p_canonical_pricing_model     IN VARCHAR2,
        p_canonical_unit_family       IN VARCHAR2,
        p_canonical_dimension_json    IN CLOB,
        p_raw_payload                 IN CLOB
    ) AS
    BEGIN
        INSERT INTO mct_cost_data (
            cloud_account_id,
            resource_id,
            billing_period_start,
            billing_period_end,
            usage_date,
            service_name,
            cost_category,
            currency_code,
            usage_quantity,
            usage_unit,
            cost_amount,
            canonical_service_category,
            canonical_pricing_model,
            canonical_unit_family,
            canonical_dimension_json,
            raw_payload
        ) VALUES (
            p_cloud_account_id,
            p_resource_id,
            p_billing_period_start,
            p_billing_period_end,
            p_usage_date,
            TRIM(p_service_name),
            UPPER(TRIM(p_cost_category)),
            NVL(UPPER(TRIM(p_currency_code)), 'USD'),
            NVL(p_usage_quantity, 0),
            p_usage_unit,
            p_cost_amount,
            p_canonical_service_category,
            p_canonical_pricing_model,
            p_canonical_unit_family,
            p_canonical_dimension_json,
            p_raw_payload
        );

        INSERT INTO mct_audit_logs (
            entity_name,
            entity_key,
            action_name,
            action_by,
            action_notes
        ) VALUES (
            'MCT_COST_DATA',
            TO_CHAR(p_cloud_account_id) || ':' || TO_CHAR(p_usage_date, 'YYYYMMDD'),
            'INSERT_COST_DATA',
            'SYSTEM',
            'Cost data inserted through mct_cost_pkg.insert_cost_data'
        );
    END insert_cost_data;

    PROCEDURE aggregate_monthly_cost(
        p_month_start IN DATE,
        p_result      OUT SYS_REFCURSOR
    ) AS
        l_month_start DATE := TRUNC(p_month_start, 'MM');
        l_month_end   DATE := ADD_MONTHS(TRUNC(p_month_start, 'MM'), 1);
    BEGIN
        OPEN p_result FOR
            SELECT
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code,
                SUM(cd.cost_amount) AS total_monthly_cost,
                SUM(cd.usage_quantity) AS total_usage_quantity
            FROM mct_cost_data cd
            JOIN mct_cloud_accounts ca
              ON ca.cloud_account_id = cd.cloud_account_id
            WHERE cd.usage_date >= l_month_start
              AND cd.usage_date < l_month_end
            GROUP BY
                ca.cloud_provider,
                ca.account_name,
                cd.service_name,
                cd.canonical_service_category,
                cd.currency_code
            ORDER BY
                ca.cloud_provider,
                ca.account_name,
                cd.service_name;
    END aggregate_monthly_cost;

    PROCEDURE cleanup_old_data(
        p_retain_months IN NUMBER DEFAULT 12
    ) AS
        l_cutoff_date DATE := ADD_MONTHS(TRUNC(SYSDATE, 'MM'), -1 * p_retain_months);
    BEGIN
        DELETE FROM mct_cost_data
        WHERE usage_date < l_cutoff_date;

        INSERT INTO mct_audit_logs (
            entity_name,
            entity_key,
            action_name,
            action_by,
            action_notes
        ) VALUES (
            'MCT_COST_DATA',
            TO_CHAR(l_cutoff_date, 'YYYYMMDD'),
            'CLEANUP_OLD_DATA',
            'SYSTEM',
            'Deleted cost data older than retention window of ' || TO_CHAR(p_retain_months) || ' months'
        );
    END cleanup_old_data;
END mct_cost_pkg;
/
