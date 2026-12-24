#!/usr/bin/env python3
# ==============================================================================
# Bootstrap Admin User Script for NexaAI Workspace
# ==============================================================================
# Creates the initial superuser admin account
# ==============================================================================

import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.core.config import settings
from app.models.user import User
from app.core.security import get_password_hash


async def bootstrap_admin():
    """Create or update the initial admin user."""
    
    # Get admin credentials from environment
    admin_email = os.getenv("FIRST_SUPERUSER", "admin@example.com")
    admin_password = os.getenv("FIRST_SUPERUSER_PASSWORD")
    
    if not admin_password:
        print("ERROR: FIRST_SUPERUSER_PASSWORD environment variable not set")
        print("Generate a secure password with:")
        print("  python -c \"import secrets; print(secrets.token_urlsafe(32))\"")
        sys.exit(1)
    
    print(f"Bootstrapping admin user: {admin_email}")
    
    # Create engine
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        try:
            # Check if admin already exists
            result = await session.execute(
                select(User).where(User.email == admin_email)
            )
            admin = result.scalar_one_or_none()
            
            if admin:
                print(f"Admin user {admin_email} already exists.")
                
                # Update password and ensure superuser status
                admin.hashed_password = get_password_hash(admin_password)
                admin.is_superuser = True
                admin.is_active = True
                admin.is_verified = True
                
                await session.commit()
                print(f"Updated admin user: {admin_email}")
            else:
                # Create new admin user
                admin = User(
                    email=admin_email,
                    full_name="System Administrator",
                    hashed_password=get_password_hash(admin_password),
                    is_superuser=True,
                    is_active=True,
                    is_verified=True,
                )
                session.add(admin)
                await session.commit()
                print(f"Created admin user: {admin_email}")
            
            print("✅ Admin bootstrap completed successfully!")
            
        except Exception as e:
            await session.rollback()
            print(f"\n❌ Error bootstrapping admin: {e}")
            raise
        finally:
            await engine.dispose()


def main():
    """Entry point."""
    asyncio.run(bootstrap_admin())


if __name__ == "__main__":
    main()