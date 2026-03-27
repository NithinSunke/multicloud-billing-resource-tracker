INSERT INTO mct_users (
    email,
    full_name,
    password_hash,
    is_active
)
SELECT
    'admin@multicloud.local',
    'Platform Administrator',
    '$2b$12$g2WyMbykr0xN7G3udR8F7.4XklwA1N8Hfk6ZV8nQx3UtC4RzA1n9q',
    'Y'
FROM dual
WHERE NOT EXISTS (
    SELECT 1
    FROM mct_users
    WHERE email = 'admin@multicloud.local'
);

COMMIT;
