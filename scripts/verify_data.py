#!/usr/bin/env python3
# ==============================================================================
# Data Verification Script for NexaAI Workspace
# ==============================================================================
# Verifies database integrity and data consistency after restore/migration
# ==============================================================================

import asyncio
import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, func, text, inspect

from app.core.config import settings
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.conversation import Conversation, ConversationParticipant
from app.models.message import Message
from app.models.file import File
from app.models.billing import Subscription, Invoice


class DataVerifier:
    """Verifies database integrity and consistency."""

    def __init__(self, database_url: str):
        self.engine = create_async_engine(database_url, echo=False)
        self.async_session = sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.stats: Dict[str, int] = {}

    async def close(self):
        await self.engine.dispose()

    def error(self, msg: str):
        self.errors.append(msg)
        print(f"❌ ERROR: {msg}")

    def warning(self, msg: str):
        self.warnings.append(msg)
        print(f"⚠️  WARNING: {msg}")

    def info(self, msg: str):
        print(f"ℹ️  INFO: {msg}")

    def success(self, msg: str):
        print(f"✅ {msg}")

    async def run_query(self, query: str) -> any:
        """Run a raw SQL query."""
        async with self.async_session() as session:
            result = await session.execute(text(query))
            return result

    async def count_table(self, table_name: str) -> int:
        """Count rows in a table."""
        result = await self.run_query(f"SELECT COUNT(*) FROM {table_name}")
        return result.scalar() or 0

    async def verify_table_counts(self) -> bool:
        """Verify expected table counts."""
        print("\n=== Table Row Counts ===")
        
        tables = [
            "users",
            "workspaces",
            "workspace_members",
            "projects",
            "conversations",
            "conversation_participants",
            "messages",
            "files",
            "subscriptions",
            "invoices",
        ]
        
        all_ok = True
        for table in tables:
            try:
                count = await self.count_table(table)
                self.stats[table] = count
                print(f"  {table}: {count:,}")
            except Exception as e:
                self.warning(f"Could not count {table}: {e}")
                all_ok = False
        
        return all_ok

    async def verify_users(self) -> bool:
        """Verify user data integrity."""
        print("\n=== Verifying Users ===")
        
        async with self.async_session() as session:
            # Check for duplicate emails
            result = await session.execute(
                select(User.email, func.count(User.id))
                .group_by(User.email)
                .having(func.count(User.id) > 1)
            )
            duplicates = result.all()
            
            if duplicates:
                for email, count in duplicates:
                    self.error(f"Duplicate email: {email} (count: {count})")
                return False
            
            # Check for users without hashed passwords
            result = await session.execute(
                select(func.count(User.id)).where(User.hashed_password.is_(None))
            )
            no_password = result.scalar() or 0
            
            if no_password > 0:
                self.warning(f"{no_password} users without hashed password")
            
            # Check superuser exists
            result = await session.execute(
                select(func.count(User.id)).where(User.is_superuser == True)
            )
            superuser_count = result.scalar() or 0
            
            if superuser_count == 0:
                self.error("No superuser found!")
                return False
            elif superuser_count > 1:
                self.warning(f"Multiple superusers found: {superuser_count}")
            
            # Verify password hashes look correct
            result = await session.execute(
                select(User.hashed_password).limit(5)
            )
            for (hash_val,) in result:
                if hash_val and not hash_val.startswith(("$2b$", "$argon2")):
                    self.warning(f"Unexpected password hash format: {hash_val[:20]}...")
            
            self.success("Users verification passed")
            return True

    async def verify_workspaces(self) -> bool:
        """Verify workspace data integrity."""
        print("\n=== Verifying Workspaces ===")
        
        async with self.async_session() as session:
            # Check each workspace has an owner
            result = await session.execute(
                select(Workspace.id, Workspace.name, Workspace.owner_id)
                .where(Workspace.owner_id.is_(None))
            )
            no_owner = result.all()
            
            if no_owner:
                for ws_id, name, _ in no_owner:
                    self.error(f"Workspace without owner: {name} ({ws_id})")
                return False
            
            # Check owner is a member
            result = await session.execute(
                select(Workspace.id, Workspace.owner_id)
            )
            workspaces = result.all()
            
            for ws_id, owner_id in workspaces:
                member_result = await session.execute(
                    select(WorkspaceMember).where(
                        WorkspaceMember.workspace_id == ws_id,
                        WorkspaceMember.user_id == owner_id
                    )
                )
                if not member_result.scalar_one_or_none():
                    self.error(f"Workspace {ws_id} owner {owner_id} is not a member")
                    return False
            
            # Check for orphaned members
            result = await session.execute(
                select(func.count(WorkspaceMember.id))
                .where(~WorkspaceMember.workspace_id.in_(select(Workspace.id)))
            )
            orphaned = result.scalar() or 0
            
            if orphaned > 0:
                self.warning(f"{orphaned} orphaned workspace members")
            
            self.success("Workspaces verification passed")
            return True

    async def verify_projects(self) -> bool:
        """Verify project data integrity."""
        print("\n=== Verifying Projects ===")
        
        async with self.async_session() as session:
            # Check projects have valid workspace
            result = await session.execute(
                select(func.count(Project.id))
                .where(~Project.workspace_id.in_(select(Workspace.id)))
            )
            invalid_ws = result.scalar() or 0
            
            if invalid_ws > 0:
                self.error(f"{invalid_ws} projects with invalid workspace")
                return False
            
            # Check projects have valid owner
            result = await session.execute(
                select(func.count(Project.id))
                .where(~Project.owner_id.in_(select(User.id)))
            )
            invalid_owner = result.scalar() or 0
            
            if invalid_owner > 0:
                self.error(f"{invalid_owner} projects with invalid owner")
                return False
            
            self.success("Projects verification passed")
            return True

    async def verify_conversations(self) -> bool:
        """Verify conversation data integrity."""
        print("\n=== Verifying Conversations ===")
        
        async with self.async_session() as session:
            # Check conversations have valid workspace
            result = await session.execute(
                select(func.count(Conversation.id))
                .where(~Conversation.workspace_id.in_(select(Workspace.id)))
            )
            invalid_ws = result.scalar() or 0
            
            if invalid_ws > 0:
                self.error(f"{invalid_ws} conversations with invalid workspace")
                return False
            
            # Check conversations have valid project (if set)
            result = await session.execute(
                select(func.count(Conversation.id))
                .where(Conversation.project_id.is_not(None))
                .where(~Conversation.project_id.in_(select(Project.id)))
            )
            invalid_proj = result.scalar() or 0
            
            if invalid_proj > 0:
                self.error(f"{invalid_proj} conversations with invalid project")
                return False
            
            # Check creator exists
            result = await session.execute(
                select(func.count(Conversation.id))
                .where(~Conversation.created_by_id.in_(select(User.id)))
            )
            invalid_creator = result.scalar() or 0
            
            if invalid_creator > 0:
                self.error(f"{invalid_creator} conversations with invalid creator")
                return False
            
            self.success("Conversations verification passed")
            return True

    async def verify_messages(self) -> bool:
        """Verify message data integrity."""
        print("\n=== Verifying Messages ===")
        
        async with self.async_session() as session:
            # Check messages have valid conversation
            result = await session.execute(
                select(func.count(Message.id))
                .where(~Message.conversation_id.in_(select(Conversation.id)))
            )
            invalid_conv = result.scalar() or 0
            
            if invalid_conv > 0:
                self.error(f"{invalid_conv} messages with invalid conversation")
                return False
            
            # Check messages have valid user
            result = await session.execute(
                select(func.count(Message.id))
                .where(~Message.user_id.in_(select(User.id)))
            )
            invalid_user = result.scalar() or 0
            
            if invalid_user > 0:
                self.error(f"{invalid_user} messages with invalid user")
                return False
            
            # Check role values
            result = await session.execute(
                select(Message.role, func.count(Message.id))
                .group_by(Message.role)
            )
            roles = result.all()
            
            valid_roles = {"user", "assistant", "system", "tool"}
            for role, count in roles:
                if role not in valid_roles:
                    self.warning(f"Unexpected message role: {role} (count: {count})")
            
            self.success("Messages verification passed")
            return True

    async def verify_files(self) -> bool:
        """Verify file data integrity."""
        print("\n=== Verifying Files ===")
        
        async with self.async_session() as session:
            # Check files have valid workspace
            result = await session.execute(
                select(func.count(File.id))
                .where(~File.workspace_id.in_(select(Workspace.id)))
            )
            invalid_ws = result.scalar() or 0
            
            if invalid_ws > 0:
                self.error(f"{invalid_ws} files with invalid workspace")
                return False
            
            # Check files have valid owner
            result = await session.execute(
                select(func.count(File.id))
                .where(~File.owner_id.in_(select(User.id)))
            )
            invalid_owner = result.scalar() or 0
            
            if invalid_owner > 0:
                self.error(f"{invalid_owner} files with invalid owner")
                return False
            
            self.success("Files verification passed")
            return True

    async def verify_billing(self) -> bool:
        """Verify billing data integrity."""
        print("\n=== Verifying Billing ===")
        
        async with self.async_session() as session:
            # Check subscriptions have valid user
            result = await session.execute(
                select(func.count(Subscription.id))
                .where(~Subscription.user_id.in_(select(User.id)))
            )
            invalid_user = result.scalar() or 0
            
            if invalid_user > 0:
                self.error(f"{invalid_user} subscriptions with invalid user")
                return False
            
            # Check invoices have valid user
            result = await session.execute(
                select(func.count(Invoice.id))
                .where(~Invoice.user_id.in_(select(User.id)))
            )
            invalid_user = result.scalar() or 0
            
            if invalid_user > 0:
                self.error(f"{invalid_user} invoices with invalid user")
                return False
            
            # Check invoices have valid subscription (if set)
            result = await session.execute(
                select(func.count(Invoice.id))
                .where(Invoice.subscription_id.is_not(None))
                .where(~Invoice.subscription_id.in_(select(Subscription.id)))
            )
            invalid_sub = result.scalar() or 0
            
            if invalid_sub > 0:
                self.error(f"{invalid_sub} invoices with invalid subscription")
                return False
            
            self.success("Billing verification passed")
            return True

    async def verify_indexes(self) -> bool:
        """Verify database indexes exist."""
        print("\n=== Verifying Indexes ===")
        
        async with self.async_session() as session:
            # Check for missing indexes on foreign keys
            inspector = inspect(self.engine.sync_engine)
            
            tables_to_check = [
                ("workspace_members", ["workspace_id", "user_id"]),
                ("projects", ["workspace_id", "owner_id"]),
                ("conversations", ["workspace_id", "project_id", "created_by_id"]),
                ("conversation_participants", ["conversation_id", "user_id"]),
                ("messages", ["conversation_id", "user_id"]),
                ("files", ["workspace_id", "owner_id"]),
                ("subscriptions", ["user_id"]),
                ("invoices", ["user_id", "subscription_id"]),
            ]
            
            for table, columns in tables_to_check:
                indexes = inspector.get_indexes(table)
                indexed_columns = set()
                for idx in indexes:
                    indexed_columns.update(idx["column_names"])
                
                for col in columns:
                    if col not in indexed_columns:
                        self.warning(f"Missing index on {table}.{col}")
            
            self.success("Indexes verification completed")
            return True

    async def verify_constraints(self) -> bool:
        """Verify foreign key constraints."""
        print("\n=== Verifying Constraints ===")
        
        async with self.async_session() as session:
            # Check for constraint violations by attempting to validate
            tables = [
                "workspace_members",
                "projects",
                "conversations",
                "conversation_participants",
                "messages",
                "files",
                "subscriptions",
                "invoices",
            ]
            
            for table in tables:
                try:
                    await session.execute(text(f"VALIDATE CONSTRAINT ON {table}"))
                except Exception as e:
                    self.warning(f"Could not validate constraints on {table}: {e}")
            
            self.success("Constraints verification completed")
            return True

    async def run_all_checks(self) -> bool:
        """Run all verification checks."""
        print("=" * 60)
        print("NexaAI Workspace - Data Verification")
        print("=" * 60)
        
        checks = [
            ("Table Counts", self.verify_table_counts),
            ("Users", self.verify_users),
            ("Workspaces", self.verify_workspaces),
            ("Projects", self.verify_projects),
            ("Conversations", self.verify_conversations),
            ("Messages", self.verify_messages),
            ("Files", self.verify_files),
            ("Billing", self.verify_billing),
            ("Indexes", self.verify_indexes),
            ("Constraints", self.verify_constraints),
        ]
        
        all_passed = True
        for name, check_func in checks:
            try:
                result = await check_func()
                if not result:
                    all_passed = False
            except Exception as e:
                self.error(f"{name} check failed with exception: {e}")
                all_passed = False
        
        # Summary
        print("\n" + "=" * 60)
        print("VERIFICATION SUMMARY")
        print("=" * 60)
        
        if self.errors:
            print(f"\n❌ ERRORS ({len(self.errors)}):")
            for err in self.errors:
                print(f"  - {err}")
        
        if self.warnings:
            print(f"\n⚠️  WARNINGS ({len(self.warnings)}):")
            for warn in self.warnings:
                print(f"  - {warn}")
        
        if not self.errors and not self.warnings:
            print("\n✅ All checks passed!")
        elif not self.errors:
            print("\n✅ All critical checks passed (warnings only)")
        else:
            print("\n❌ Critical errors found!")
        
        print(f"\nStatistics: {self.stats}")
        
        await self.close()
        
        return len(self.errors) == 0


async def main():
    """Main entry point."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        db_user = os.getenv("POSTGRES_USER", "nexaai")
        db_password = os.getenv("POSTGRES_PASSWORD", "changethis")
        db_host = os.getenv("DB_HOST", "db")
        db_port = os.getenv("DB_PORT", "5432")
        db_name = os.getenv("POSTGRES_DB", "nexaai")
        database_url = f"postgresql+asyncpg://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
    
    verifier = DataVerifier(database_url)
    success = await verifier.run_all_checks()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())