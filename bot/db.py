import asyncpg
import logging
import asyncio
import os
from pathlib import Path
from bot.config import DATABASE_URL

log = logging.getLogger(__name__)

class Database:
    def __init__(self):
        self.pool = None

    async def connect(self):
        retries = 5
        for i in range(retries):
            try:
                # Disable statement cache for pgBouncer (transaction pooler) if used.
                # Supabase session pooler works fine, but safe default is 0 for generic pooling.
                self.pool = await asyncpg.create_pool(
                    DATABASE_URL,
                    min_size=1,
                    max_size=5,
                    statement_cache_size=0
                )
                log.info("Connected to database successfully.")
                break
            except Exception as e:
                log.error(f"Database connection error: {e}")
                if i < retries - 1:
                    await asyncio.sleep(2 ** i)
                else:
                    raise e

    async def close(self):
        if self.pool:
            await self.pool.close()
            log.info("Database connection closed.")

    async def run_migrations(self):
        """
        Applies migrations idempotently. Uses advisory locks to ensure
        multiple instances don't run migrations concurrently.
        """
        migrations_dir = Path(__file__).parent.parent / "migrations"
        if not migrations_dir.exists():
            log.warning("Migrations directory not found.")
            return

        async with self.pool.acquire() as conn:
            # 1029384756 is a random 64-bit int lock ID
            lock_id = 1029384756
            await conn.execute("SELECT pg_advisory_lock($1)", lock_id)
            try:
                # Very simple migration tracking
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS migrations_applied (
                        filename TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ DEFAULT now()
                    )
                """)
                
                migrations = sorted(migrations_dir.glob("*.sql"))
                for migration in migrations:
                    row = await conn.fetchrow("SELECT filename FROM migrations_applied WHERE filename = $1", migration.name)
                    if not row:
                        log.info(f"Applying migration: {migration.name}")
                        sql = migration.read_text(encoding="utf-8")
                        async with conn.transaction():
                            await conn.execute(sql)
                            await conn.execute("INSERT INTO migrations_applied (filename) VALUES ($1)", migration.name)
                        log.info(f"Successfully applied {migration.name}")
            finally:
                await conn.execute("SELECT pg_advisory_unlock($1)", lock_id)

db = Database()
