#!/usr/bin/env python3
# ==============================================================================
# Demo Data Seeding Script for NexaAI Workspace
# ==============================================================================
# Creates sample workspaces, projects, conversations, and messages for testing
# ==============================================================================

import asyncio
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.core.config import settings
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.conversation import Conversation, ConversationParticipant
from app.models.message import Message
from app.core.security import get_password_hash


# Demo data
DEMO_USERS = [
    {
        "email": "demo@example.com",
        "full_name": "Demo User",
        "password": "demopassword123",
        "is_superuser": False,
    },
    {
        "email": "alice@example.com",
        "full_name": "Alice Johnson",
        "password": "alicepassword123",
        "is_superuser": False,
    },
    {
        "email": "bob@example.com",
        "full_name": "Bob Smith",
        "password": "bobpassword123",
        "is_superuser": False,
    },
]

DEMO_WORKSPACES = [
    {
        "name": "Acme Corporation",
        "description": "Main workspace for Acme Corp team collaboration",
    },
    {
        "name": "Personal Projects",
        "description": "Personal workspace for side projects and learning",
    },
]

DEMO_PROJECTS = [
    {
        "name": "Website Redesign",
        "description": "Redesign company website with modern UI/UX",
    },
    {
        "name": "API Integration",
        "description": "Integrate third-party payment and shipping APIs",
    },
    {
        "name": "Mobile App",
        "description": "Build cross-platform mobile application",
    },
    {
        "name": "Data Pipeline",
        "description": "ETL pipeline for analytics and reporting",
    },
]

DEMO_CONVERSATIONS = [
    {
        "title": "Project Kickoff - Website Redesign",
        "messages": [
            ("alice@example.com", "Welcome everyone! Let's discuss the website redesign project."),
            ("bob@example.com", "Thanks Alice. I've prepared some initial wireframes."),
            ("demo@example.com", "Great! What's the timeline looking like?"),
            ("alice@example.com", "We're targeting 8 weeks. Phase 1: Discovery (2 weeks), Phase 2: Design (3 weeks), Phase 3: Development (3 weeks)."),
            ("bob@example.com", "I'll share the wireframes in the project channel."),
        ]
    },
    {
        "title": "API Integration Questions",
        "messages": [
            ("bob@example.com", "Has anyone worked with the Stripe API before?"),
            ("demo@example.com", "Yes, I've integrated Stripe for subscriptions. What do you need?"),
            ("bob@example.com", "We need to set up recurring billing for the new SaaS product."),
            ("demo@example.com", "I can share our implementation. We use webhooks for subscription events."),
            ("alice@example.com", "That would be helpful. Let's schedule a call to review."),
        ]
    },
    {
        "title": "Mobile App Architecture",
        "messages": [
            ("alice@example.com", "We need to decide on the mobile architecture. React Native or Flutter?"),
            ("bob@example.com", "React Native makes sense since our team knows React."),
            ("demo@example.com", "Agreed. Plus we can share code with the web app."),
            ("alice@example.com", "Let's go with React Native + Expo for faster development."),
            ("bob@example.com", "I'll set up the repo and CI/CD pipeline."),
        ]
    },
]


async def get_or_create_user(session: AsyncSession, user_data: dict) -> User:
    """Get existing user or create new one."""
    result = await session.execute(
        select(User).where(User.email == user_data["email"])
    )
    user = result.scalar_one_or_none()
    
    if not user:
        user = User(
            email=user_data["email"],
            full_name=user_data["full_name"],
            hashed_password=get_password_hash(user_data["password"]),
            is_superuser=user_data["is_superuser"],
            is_active=True,
            is_verified=True,
        )
        session.add(user)
        await session.flush()
        print(f"Created user: {user.email}")
    else:
        print(f"User exists: {user.email}")
    
    return user


async def create_workspace(session: AsyncSession, owner: User, ws_data: dict) -> Workspace:
    """Create workspace with owner as admin."""
    workspace = Workspace(
        name=ws_data["name"],
        description=ws_data["description"],
        owner_id=owner.id,
    )
    session.add(workspace)
    await session.flush()
    
    # Add owner as admin member
    member = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=owner.id,
        role="admin",
    )
    session.add(member)
    
    print(f"Created workspace: {workspace.name}")
    return workspace


async def create_project(session: AsyncSession, workspace: Workspace, owner: User, proj_data: dict) -> Project:
    """Create project in workspace."""
    project = Project(
        workspace_id=workspace.id,
        name=proj_data["name"],
        description=proj_data["description"],
        owner_id=owner.id,
    )
    session.add(project)
    await session.flush()
    print(f"Created project: {project.name} in {workspace.name}")
    return project


async def create_conversation(
    session: AsyncSession, 
    workspace: Workspace, 
    project: Project, 
    creator: User, 
    conv_data: dict
) -> Conversation:
    """Create conversation with messages."""
    conversation = Conversation(
        workspace_id=workspace.id,
        project_id=project.id,
        title=conv_data["title"],
        created_by_id=creator.id,
    )
    session.add(conversation)
    await session.flush()
    
    # Add creator as participant
    participant = ConversationParticipant(
        conversation_id=conversation.id,
        user_id=creator.id,
    )
    session.add(participant)
    
    # Add messages
    for i, (author_email, content) in enumerate(conv_data["messages"]):
        # Find author
        result = await session.execute(
            select(User).where(User.email == author_email)
        )
        author = result.scalar_one_or_none()
        
        if author:
            # Add author as participant if not already
            existing = await session.execute(
                select(ConversationParticipant).where(
                    ConversationParticipant.conversation_id == conversation.id,
                    ConversationParticipant.user_id == author.id
                )
            )
            if not existing.scalar_one_or_none():
                participant = ConversationParticipant(
                    conversation_id=conversation.id,
                    user_id=author.id,
                )
                session.add(participant)
            
            # Create message
            message = Message(
                conversation_id=conversation.id,
                user_id=author.id,
                content=content,
                role="user",
                created_at=datetime.utcnow() - timedelta(minutes=len(conv_data["messages"]) - i),
            )
            session.add(message)
    
    print(f"Created conversation: {conversation.title} with {len(conv_data['messages'])} messages")
    return conversation


async def seed_demo_data():
    """Main seeding function."""
    print("Starting demo data seeding...")
    
    # Create engine
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        try:
            # Create demo users
            users = {}
            for user_data in DEMO_USERS:
                user = await get_or_create_user(session, user_data)
                users[user_data["email"]] = user
            
            await session.commit()
            
            # Get admin user (first superuser)
            admin_result = await session.execute(
                select(User).where(User.is_superuser == True).limit(1)
            )
            admin = admin_result.scalar_one_or_none()
            
            if not admin:
                # Use first demo user as admin
                admin = users["demo@example.com"]
            
            # Create workspaces
            workspaces = {}
            for ws_data in DEMO_WORKSPACES:
                workspace = await create_workspace(session, admin, ws_data)
                workspaces[ws_data["name"]] = workspace
                
                # Add demo users as members
                for user in users.values():
                    if user.id != admin.id:
                        member = WorkspaceMember(
                            workspace_id=workspace.id,
                            user_id=user.id,
                            role="member",
                        )
                        session.add(member)
            
            await session.commit()
            
            # Create projects
            projects = {}
            for i, proj_data in enumerate(DEMO_PROJECTS):
                # Distribute projects across workspaces
                ws_name = list(workspaces.keys())[i % len(workspaces)]
                workspace = workspaces[ws_name]
                project = await create_project(session, workspace, admin, proj_data)
                projects[proj_data["name"]] = project
            
            await session.commit()
            
            # Create conversations
            for i, conv_data in enumerate(DEMO_CONVERSATIONS):
                proj_name = list(projects.keys())[i % len(projects)]
                project = projects[proj_name]
                workspace = project.workspace
                creator = users["demo@example.com"]
                
                await create_conversation(
                    session, workspace, project, creator, conv_data
                )
            
            await session.commit()
            print("\n✅ Demo data seeding completed successfully!")
            
        except Exception as e:
            await session.rollback()
            print(f"\n❌ Error seeding demo data: {e}")
            raise
        finally:
            await engine.dispose()


def main():
    """Entry point."""
    asyncio.run(seed_demo_data())


if __name__ == "__main__":
    main()