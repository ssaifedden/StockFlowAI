# Core database schema bootstrap

The authentication database contains a small set of legacy/reference tables whose Django models use `managed = False`: `companies`, `roles`, `permissions`, `user_roles`, and `role_permissions`.

Django migrations intentionally do not own these tables. A fresh database therefore needs an explicit, repeatable bootstrap before the application can use the authentication schema.

## Safety behavior

The `bootstrap_core_tables` management command:

- creates only missing tables in the selected database;
- preserves tables that already exist;
- never drops, truncates, or rewrites existing data;
- uses Django model metadata, including the declared primary keys and foreign keys;
- separates tables needed before migrations from relationship tables that depend on the migrated `auth_users` table.

Run it against an empty/new authentication database or after taking a verified backup when working with an existing environment. It does not provision PostgreSQL databases, roles, passwords, or grants.

## Fresh database setup order

1. Configure all six database names and credentials in the environment.
2. Create the six PostgreSQL databases and provision least-privilege runtime roles.
3. Create the prerequisite core tables in the authentication database:

   ```bash
   python manage.py bootstrap_core_tables --stage pre-migrate --database default
   ```

4. Apply Django migrations to each database:

   ```bash
   python manage.py migrate --database default
   python manage.py migrate --database catalog
   python manage.py migrate --database inventory
   python manage.py migrate --database crm
   python manage.py migrate --database sales
   python manage.py migrate --database purchases
   ```

5. Create the role relationship tables after `auth_users` exists:

   ```bash
   python manage.py bootstrap_core_tables --stage post-migrate --database default
   ```

6. Create the default application roles. This command preserves existing roles and does not grant permissions:

   ```bash
   python manage.py sync_default_roles --database default
   ```

7. Synchronize the application permission catalogue:

   ```bash
   python manage.py sync_permission_codes
   ```

8. Grant the permission catalogue to ADMIN roles only when explicitly intended:

   ```bash
   python manage.py sync_permission_codes --grant-admin
   ```

The final command changes role grants and is intentionally opt-in. Confirm the intended ADMIN roles before running it.

## Existing installations

For an existing installation, first inspect the authentication database and take a backup. Run the pre-migrate and post-migrate stages; existing tables are reported and preserved. Then run the permission sync command. Do not assume that a table's presence proves its columns or constraints match the current models: schema drift requires a separate reviewed migration plan.

## Verification

After setup, inspect the five tables in the authentication database and confirm that the permission catalogue is present. The application test suite and the multi-database integrity audit should be run as a separate validation phase before release.
