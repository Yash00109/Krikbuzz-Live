"""
Neon PostgreSQL connectivity and write load estimation test.
This script tests Neon free tier connectivity and estimates database usage
for continuous writes (1 ball every 3 seconds = 28,800 balls/day).
"""
import os
import asyncio
import asyncpg
from datetime import datetime, timezone

# Neon connection string format:
# postgresql://user:password@ep-xxx.region.neon.tech/dbname?sslmode=require
# For testing, we'll use environment variable or a placeholder
NEON_DATABASE_URL = os.environ.get("NEON_DATABASE_URL", "")

# Simulated ball data structure
BALL_SCHEMA = """
CREATE TABLE IF NOT EXISTS balls (
    id BIGSERIAL PRIMARY KEY,
    match_id VARCHAR(50) NOT NULL,
    seq BIGINT NOT NULL,
    runs SMALLINT NOT NULL,
    is_wicket BOOLEAN NOT NULL,
    is_extra BOOLEAN NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_balls_match_seq ON balls(match_id, seq);
"""

PREDICTIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    id BIGSERIAL PRIMARY KEY,
    match_id VARCHAR(50) NOT NULL,
    user_id VARCHAR(50) NOT NULL,
    innings SMALLINT NOT NULL,
    over_num SMALLINT NOT NULL,
    bucket VARCHAR(10) NOT NULL,  -- '0-5', '6-10', '11+'
    created_at TIMESTAMPTZ DEFAULT NOW(),
    scored_at TIMESTAMPTZ,
    points SMALLINT DEFAULT 0,
    UNIQUE(match_id, user_id, innings, over_num)
);
"""

CHAT_SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGSERIAL PRIMARY KEY,
    match_id VARCHAR(50) NOT NULL,
    user_id VARCHAR(50) NOT NULL,
    text TEXT NOT NULL,
    is_abusive BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_match_created ON chat_messages(match_id, created_at);
"""


async def check_connection():
    """Test basic Neon connectivity."""
    if not NEON_DATABASE_URL:
        print("NEON_DATABASE_URL not set - skipping connection test")
        print("Set NEON_DATABASE_URL environment variable to test")
        return False

    conn = None
    try:
        conn = await asyncpg.connect(NEON_DATABASE_URL, timeout=10)
        version = await conn.fetchval("SELECT version()")
        print(f"✓ Connected to PostgreSQL: {version}")

        # Test schema creation
        await conn.execute(BALL_SCHEMA)
        await conn.execute(PREDICTIONS_SCHEMA)
        await conn.execute(CHAT_SCHEMA)
        print("✓ Schema created successfully")

        # Test insert
        await conn.execute("""
            INSERT INTO balls (match_id, seq, runs, is_wicket, is_extra, timestamp)
            VALUES ($1, $2, $3, $4, $5, $6)
        """, "demo", 1, 4, False, False, datetime.now(timezone.utc))
        print("✓ Test insert successful")

        # Test query
        count = await conn.fetchval("SELECT COUNT(*) FROM balls WHERE match_id = $1", "demo")
        print(f"✓ Query successful: {count} balls in demo match")

        return True
    except Exception as e:
        print(f"✗ Database check failed: {type(e).__name__}")
        return False
    finally:
        if conn is not None:
            await conn.close()


def estimate_storage():
    """Estimate database storage for continuous operation."""
    print("\n=== Storage Estimation ===")

    # Ball record size estimate
    # id (8) + match_id (50) + seq (8) + runs (2) + is_wicket (1) + is_extra (1) + timestamp (8) + created_at (8) + overhead
    # ≈ 100 bytes per ball row
    bytes_per_ball = 150  # conservative estimate with indexes

    balls_per_day = 28800  # 1 ball per 3 seconds * 86400 seconds
    balls_per_month = balls_per_day * 30

    daily_storage = balls_per_day * bytes_per_ball
    monthly_storage = balls_per_month * bytes_per_ball

    print(f"Ball record size: ~{bytes_per_ball} bytes")
    print(f"Balls per day: {balls_per_day:,}")
    print(f"Daily storage: {daily_storage / (1024*1024):.2f} MB")
    print(f"Monthly storage: {monthly_storage / (1024*1024):.2f} MB")
    print(f"Monthly storage: {monthly_storage / (1024*1024*1024):.3f} GB")

    print("Storage above is a scenario assuming full history and 150 bytes per ball.")


def estimate_compute():
    """Illustrative dedicated compute, with a write every three seconds."""
    active_cu = 0.25
    active_hours = 24 * 30
    print(f"Estimated compute: {active_cu} CU x {active_hours} active hours"
          f" = {active_cu * active_hours:g} CU-hours per 30 days")
    print("Published Free allowance: 100 CU-hours per project per month.")


def estimate_network():
    """Illustrative transfer volume. Actual bytes and plan usage are unmeasured."""
    print("Assuming 12 MB/day returned by Neon: estimated 360 MB in 30 days.")
    print("Count database egress against the plan allowance. Private routing is unverified.")


async def main():
    print("=== Neon Free Tier Assessment ===\n")

    # Test connection if URL provided
    connected = await check_connection()

    # Always show estimates
    estimate_storage()
    estimate_compute()
    estimate_network()
    return 0 if connected or not NEON_DATABASE_URL else 1

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
