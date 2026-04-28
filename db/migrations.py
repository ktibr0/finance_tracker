"""Database schema migrations for adding new columns/tables."""

import logging

from sqlalchemy import inspect, text

from db.engine import engine

logger = logging.getLogger(__name__)

# Expected columns for each table (name -> type SQL)
_TABLE_COLUMNS = {
    'scheduled_payments': {
        'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
        'user_id': 'INTEGER NOT NULL',
        'amount': 'FLOAT NOT NULL',
        'description': 'VARCHAR(500) NOT NULL',
        'category': 'VARCHAR(50)',
        'next_payment_date': 'DATETIME NOT NULL',
        'period': 'VARCHAR(20)',
        'is_active': 'BOOLEAN DEFAULT 1',
        'last_reminded_at': 'DATETIME',
        'created_at': 'DATETIME',
    },
    'incomes': {
        'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
        'user_id': 'INTEGER NOT NULL',
        'amount': 'FLOAT NOT NULL',
        'source': 'VARCHAR(100) NOT NULL',
        'description': 'VARCHAR(500)',
        'created_at': 'DATETIME',
    },
}


async def run_migrations():
    """Run schema migrations to add new columns and tables."""
    async with engine.begin() as conn:
        def _inspect_and_migrate(sync_conn):
            inspector = inspect(sync_conn)
            existing_tables = inspector.get_table_names()

            # --- users.timezone ---
            if 'users' in existing_tables:
                columns = [col['name'] for col in inspector.get_columns('users')]
                if 'timezone' not in columns:
                    sync_conn.execute(text(
                        "ALTER TABLE users ADD COLUMN timezone VARCHAR(50) DEFAULT 'UTC'"
                    ))
                    logger.info("Added 'timezone' column to users table")

            # --- users.currency ---
            if 'users' in existing_tables:
                columns = [col['name'] for col in inspector.get_columns('users')]
                if 'currency' not in columns:
                    sync_conn.execute(text(
                        "ALTER TABLE users ADD COLUMN currency VARCHAR(3) DEFAULT 'RUB'"
                    ))
                    logger.info("Added 'currency' column to users table")

            # --- new tables: create if missing, add missing columns if exists ---
            for table_name, expected_cols in _TABLE_COLUMNS.items():
                if table_name not in existing_tables:
                    # Create table from scratch
                    cols_sql = ',\n    '.join(
                        f'{name} {typ}' for name, typ in expected_cols.items()
                    )
                    fk = ''
                    if table_name in ('scheduled_payments', 'incomes'):
                        fk = ',\n    FOREIGN KEY (user_id) REFERENCES users(id)'
                    sync_conn.execute(text(
                        f"CREATE TABLE {table_name} (\n    {cols_sql}{fk}\n)"
                    ))
                    # Indexes
                    sync_conn.execute(text(
                        f"CREATE INDEX IF NOT EXISTS ix_{table_name}_user_id "
                        f"ON {table_name}(user_id)"
                    ))
                    if table_name == 'scheduled_payments':
                        sync_conn.execute(text(
                            f"CREATE INDEX IF NOT EXISTS ix_{table_name}_next_payment_date "
                            f"ON {table_name}(next_payment_date)"
                        ))
                    elif table_name == 'incomes':
                        sync_conn.execute(text(
                            f"CREATE INDEX IF NOT EXISTS ix_{table_name}_created_at "
                            f"ON {table_name}(created_at)"
                        ))
                    logger.info(f"Created '{table_name}' table")
                else:
                    # Table exists — add any missing columns
                    existing = [col['name'] for col in inspector.get_columns(table_name)]
                    for col_name, col_type in expected_cols.items():
                        if col_name not in existing:
                            sync_conn.execute(text(
                                f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"
                            ))
                            logger.info(f"Added '{col_name}' column to {table_name} table")

            # --- scheduled_payments: add payment_type column ---
            if 'scheduled_payments' in existing_tables:
                sp_cols = [col['name'] for col in inspector.get_columns('scheduled_payments')]
                if 'payment_type' not in sp_cols:
                    sync_conn.execute(text(
                        "ALTER TABLE scheduled_payments ADD COLUMN payment_type VARCHAR(10) DEFAULT 'expense'"
                    ))
                    logger.info("Added 'payment_type' column to scheduled_payments table")

            # --- scheduled_payments: migrate period_type → period ---
            if 'scheduled_payments' in existing_tables:
                sp_cols = [col['name'] for col in inspector.get_columns('scheduled_payments')]
                if 'period_type' in sp_cols:
                    # Copy data, mapping period_type → period, then recreate table
                    sync_conn.execute(text("""
                        CREATE TABLE scheduled_payments_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL,
                            amount FLOAT NOT NULL,
                            description VARCHAR(500) NOT NULL,
                            category VARCHAR(50),
                            next_payment_date DATETIME NOT NULL,
                            period VARCHAR(20),
                            is_active BOOLEAN DEFAULT 1,
                            last_reminded_at DATETIME,
                            created_at DATETIME,
                            FOREIGN KEY (user_id) REFERENCES users(id)
                        )
                    """))
                    # Map old period_type values to new period column
                    sync_conn.execute(text("""
                        INSERT INTO scheduled_payments_new
                            (id, user_id, amount, description, category,
                             next_payment_date, period, is_active, last_reminded_at, created_at)
                        SELECT id, user_id, amount, description, category,
                               next_payment_date, period_type, is_active, last_reminded_at, created_at
                        FROM scheduled_payments
                    """))
                    sync_conn.execute(text("DROP TABLE scheduled_payments"))
                    sync_conn.execute(text(
                        "ALTER TABLE scheduled_payments_new RENAME TO scheduled_payments"
                    ))
                    sync_conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_scheduled_payments_user_id "
                        "ON scheduled_payments(user_id)"
                    ))
                    sync_conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_scheduled_payments_next_payment_date "
                        "ON scheduled_payments(next_payment_date)"
                    ))
                    logger.info("Migrated scheduled_payments: period_type → period")

            # --- incomes: drop legacy 'category' column if exists ---
            if 'incomes' in existing_tables:
                income_cols = [col['name'] for col in inspector.get_columns('incomes')]
                if 'category' in income_cols:
                    sync_conn.execute(text("""
                        CREATE TABLE incomes_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL,
                            amount FLOAT NOT NULL,
                            source VARCHAR(100) NOT NULL,
                            description VARCHAR(500),
                            created_at DATETIME,
                            FOREIGN KEY (user_id) REFERENCES users(id)
                        )
                    """))
                    sync_conn.execute(text("""
                        INSERT INTO incomes_new (id, user_id, amount, source, description, created_at)
                        SELECT id, user_id, amount, source, description, created_at FROM incomes
                    """))
                    sync_conn.execute(text("DROP TABLE incomes"))
                    sync_conn.execute(text("ALTER TABLE incomes_new RENAME TO incomes"))
                    sync_conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_incomes_user_id ON incomes(user_id)"
                    ))
                    sync_conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_incomes_created_at ON incomes(created_at)"
                    ))
                    logger.info("Dropped legacy 'category' column from incomes table")

        await conn.run_sync(_inspect_and_migrate)
        logger.info("Migrations completed successfully")
