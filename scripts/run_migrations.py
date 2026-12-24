#!/usr/bin/env python3
# ==============================================================================
# Run Migrations Script for NexaAI Workspace
# ==============================================================================
# Runs database migrations with proper error handling and verification
# ==============================================================================

import asyncio
import os
import sys
import subprocess
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text


async def check_database_connection(database_url: str) -> bool:
    """Check if database is accessible."""
    try:
        engine = create_async_engine(database_url)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return True
    except Exception as e:
        print(f"Database connection failed: {e}")
        return False


async def wait_for_database(database_url: str, timeout: int = 60, interval: int = 2) -> bool:
    """Wait for database to become available."""
    print(f"Waiting for database (timeout: {timeout}s)...")
    start = asyncio.get_event_loop().time()
    
    while asyncio.get_event_loop().time() - start < timeout:
        if await check_database_connection(database_url):
            print("Database is ready!")
            return True
        await asyncio.sleep(interval)
        print(".", end="", flush=True)
    
    print("\nTimeout waiting for database")
    return False


def run_alembic_command(command: list, cwd: Path) -> int:
    """Run an alembic command and return exit code."""
    env = os.environ.copy()
    # Ensure PYTHONPATH includes backend
    env["PYTHONPATH"] = str(cwd / "backend")
    
    result = subprocess.run(
        command,
        cwd=cwd / "backend",
        env=env,
        capture_output=True,
        text=True,
    )
    
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    
    return result.returncode


async def run_migrations():
    """Main migration function."""
    project_root = Path(__file__).parent.parent
    backend_dir = project_root / "backend"
    
    # Get database URL from environment or config
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        # Construct from components
        db_user = os.getenv("POSTGRES_USER", "nexaai")
        db_password = os.getenv("POSTGRES_PASSWORD", "changethis")
        db_host = os.getenv("DB_HOST", "db")
        db_port = os.getenv("DB_PORT", "5432")
        db_name = os.getenv("POSTGRES_DB", "nexaai")
        database_url = f"postgresql+asyncpg://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
    
    print(f"Running migrations for: {database_url.split('@')[1] if '@' in database_url else 'local'}")
    
    # Wait for database
    if not await wait_for_database(database_url):
        sys.exit(1)
    
    # Check current migration status
    print("\n--- Current Migration Status ---")
    run_alembic_command(["uv", "run", "alembic", "current"], project_root)
    
    # Show pending migrations
    print("\n--- Pending Migrations ---")
    run_alembic_command(["uv", "run", "alembic", "heads"], project_root)
    
    # Run migrations
    print("\n--- Running Migrations ---")
    exit_code = run_alembic_command(["uv", "run", "alembic", "upgrade", "head"], project_root)
    
    if exit_code != 0:
        print("\n❌ Migrations failed!")
        sys.exit(exit_code)
    
    # Verify migration
    print("\n--- Migration Verification ---")
    run_alembic_command(["uv", "run", "alembic", "current"], project_root)
    
    # Check for drift
    print("\n--- Checking for Drift ---")
    drift_result = run_alembic_command([
        "uv", "run", "alembic", "revision", 
        "--autogenerate", "-m", "drift_check", "--head=head"
    ], project_root)
    
    if drift_result == 0:
        # Check if any migration files were generated
        import glob
        new_migrations = glob.glob(str(backend_dir / "alembic" / "versions" / "*_drift_check.py"))
        if new_migrations:
            print("⚠️  Drift detected! New migration files generated:")
            for f in new_migrations:
                print(f"  - {f}")
            # Clean up drift check migration
            for f in new_migrations:
                os.remove(f)
            print("Drift check files cleaned up.")
        else:
            print("✅ No drift detected.")
    else:
        print("Could not check for drift.")
    
    print("\n✅ Migrations completed successfully!")


def main():
    """Entry point."""
    asyncio.run(run_migrations())


if __name__ == "__main__":
    main()