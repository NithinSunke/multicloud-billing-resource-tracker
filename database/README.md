# Oracle Setup

Run the SQL files in this order:

1. `001_schema.sql`
2. `002_packages.sql`
3. `003_seed.sql`
4. `004_phase2_schema.sql`
5. `005_phase2_packages.sql`
6. `006_phase2_validation.sql`
7. `007_phase4_schema.sql`
8. `013_phase9_resource_metadata.sql`
9. `015_phase9_normalization.sql`
10. `016_phase9_cost_pkg.sql`
11. `018_phase9_analytics_views.sql`
12. `019_phase10_finops_telemetry.sql`
13. `020_phase10_discovery_history.sql`
14. `021_phase11_oracle_ops.sql`
15. `022_phase11_validation.sql`

Or run the single SQL*Plus Phase 2 runbook:

- `@/app/multicloud_bill_tracker/database/010_phase2_sqlplus_runbook.sql`

To validate the full app schema and create any missing required objects:

- Validation only: `@/app/multicloud_bill_tracker/database/024_required_objects_validation.sql`
- Full bootstrap / missing object repair: `@/app/multicloud_bill_tracker/database/025_bootstrap_required_objects.sql`

The seed user is:

- Email: `admin@multicloud.local`
- Password hash: bcrypt placeholder for initial bootstrap

Replace the seed hash with a hash generated from the backend utility in production.
