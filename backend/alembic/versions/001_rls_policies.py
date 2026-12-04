"""
RLS Policies Migration for NexaAI Workspace.

Creates Row Level Security policies for all tenant-isolated tables.
This migration should be run after the base schema is created.

Tables with RLS:
- users
- workspaces
- workspace_members
- projects
- conversations
- messages
- ai_providers
- files
- documents
- document_chunks
- usage_records
- api_keys
- plans
- subscriptions
- billing_events
- audit_logs
- invitations
- teams
"""
from alembic import op
import sqlalchemy as sa

revision = '001_rls_policies'
down_revision = '000_initial_schema'
branch_labels = None
depends_on = None


# RLS Policy Templates
# Each policy uses the current_setting('app.current_user_id') and
# current_setting('app.current_workspace_id') set by the application

RLS_POLICIES = {
    'users': {
        'enable': True,
        'policies': [
            # Users can see themselves
            """
            CREATE POLICY users_self_select ON users
                FOR SELECT
                USING (id = current_setting('app.current_user_id')::uuid);
            """,
            # Superusers can see all
            """
            CREATE POLICY users_superuser_select ON users
                FOR SELECT
                USING (current_setting('app.is_superuser')::boolean = true);
            """,
            # Workspace members can see other members
            """
            CREATE POLICY users_workspace_member_select ON users
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members wm1
                        JOIN workspace_members wm2 ON wm1.workspace_id = wm2.workspace_id
                        WHERE wm1.user_id = current_setting('app.current_user_id')::uuid
                        AND wm2.user_id = users.id
                        AND wm1.is_active = true
                        AND wm2.is_active = true
                    )
                );
            """,
        ]
    },
    'workspaces': {
        'enable': True,
        'policies': [
            # Members can see their workspaces
            """
            CREATE POLICY workspaces_member_select ON workspaces
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = workspaces.id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                    )
                );
            """,
            # Owners/admins can update
            """
            CREATE POLICY workspaces_admin_update ON workspaces
                FOR UPDATE
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = workspaces.id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = workspaces.id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
            # Owners can delete
            """
            CREATE POLICY workspaces_owner_delete ON workspaces
                FOR DELETE
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = workspaces.id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role = 'owner'
                    )
                );
            """,
        ]
    },
    'workspace_members': {
        'enable': True,
        'policies': [
            # Members can see workspace membership
            """
            CREATE POLICY workspace_members_select ON workspace_members
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members wm
                        WHERE wm.workspace_id = workspace_members.workspace_id
                        AND wm.user_id = current_setting('app.current_user_id')::uuid
                        AND wm.is_active = true
                    )
                );
            """,
            # Admins can manage members
            """
            CREATE POLICY workspace_members_admin_manage ON workspace_members
                FOR ALL
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members wm
                        WHERE wm.workspace_id = workspace_members.workspace_id
                        AND wm.user_id = current_setting('app.current_user_id')::uuid
                        AND wm.is_active = true
                        AND wm.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM workspace_members wm
                        WHERE wm.workspace_id = workspace_members.workspace_id
                        AND wm.user_id = current_setting('app.current_user_id')::uuid
                        AND wm.is_active = true
                        AND wm.role IN ('owner', 'admin')
                    )
                );
            """,
        ]
    },
    'projects': {
        'enable': True,
        'policies': [
            # Members can see projects in their workspace
            """
            CREATE POLICY projects_workspace_select ON projects
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = projects.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND (
                            projects.visibility = 'public'
                            OR projects.owner_id = current_setting('app.current_user_id')::uuid
                            OR workspace_members.role IN ('owner', 'admin')
                        )
                    )
                );
            """,
            # Owners/admins can manage
            """
            CREATE POLICY projects_admin_manage ON projects
                FOR ALL
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = projects.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = projects.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
        ]
    },
    'conversations': {
        'enable': True,
        'policies': [
            # Users can see their own conversations
            """
            CREATE POLICY conversations_owner_select ON conversations
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            # Project members can see project conversations
            """
            CREATE POLICY conversations_project_select ON conversations
                FOR SELECT
                USING (
                    project_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM projects p
                        JOIN workspace_members wm ON wm.workspace_id = p.workspace_id
                        WHERE p.id = conversations.project_id
                        AND wm.user_id = current_setting('app.current_user_id')::uuid
                        AND wm.is_active = true
                    )
                );
            """,
        ]
    },
    'messages': {
        'enable': True,
        'policies': [
            # Users can see messages in their conversations
            """
            CREATE POLICY messages_conversation_select ON messages
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM conversations
                        WHERE conversations.id = messages.conversation_id
                        AND conversations.user_id = current_setting('app.current_user_id')::uuid
                    )
                );
            """,
        ]
    },
    'ai_providers': {
        'enable': True,
        'policies': [
            # Workspace admins can manage providers
            """
            CREATE POLICY ai_providers_workspace_admin ON ai_providers
                FOR ALL
                USING (
                    workspace_id IS NULL OR
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = ai_providers.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    workspace_id IS NULL OR
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = ai_providers.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
            # Superusers can see all
            """
            CREATE POLICY ai_providers_superuser ON ai_providers
                FOR SELECT
                USING (current_setting('app.is_superuser')::boolean = true);
            """,
        ]
    },
    'files': {
        'enable': True,
        'policies': [
            # Owners can see their files
            """
            CREATE POLICY files_owner_select ON files
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            # Workspace members can see workspace files
            """
            CREATE POLICY files_workspace_select ON files
                FOR SELECT
                USING (
                    workspace_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = files.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                    )
                );
            """,
        ]
    },
    'documents': {
        'enable': True,
        'policies': [
            # Same as files
            """
            CREATE POLICY documents_owner_select ON documents
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            """
            CREATE POLICY documents_workspace_select ON documents
                FOR SELECT
                USING (
                    workspace_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = documents.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                    )
                );
            """,
        ]
    },
    'document_chunks': {
        'enable': True,
        'policies': [
            # Visible if parent document is visible
            """
            CREATE POLICY document_chunks_document_select ON document_chunks
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM documents
                        WHERE documents.id = document_chunks.document_id
                        AND (
                            documents.user_id = current_setting('app.current_user_id')::uuid
                            OR (
                                documents.workspace_id IS NOT NULL AND
                                EXISTS (
                                    SELECT 1 FROM workspace_members
                                    WHERE workspace_members.workspace_id = documents.workspace_id
                                    AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                                    AND workspace_members.is_active = true
                                )
                            )
                        )
                    )
                );
            """,
        ]
    },
    'usage_records': {
        'enable': True,
        'policies': [
            # Users can see their own usage
            """
            CREATE POLICY usage_records_owner_select ON usage_records
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            # Workspace admins can see workspace usage
            """
            CREATE POLICY usage_records_workspace_admin ON usage_records
                FOR SELECT
                USING (
                    workspace_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = usage_records.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
        ]
    },
    'api_keys': {
        'enable': True,
        'policies': [
            # Owners can manage their API keys
            """
            CREATE POLICY api_keys_owner_all ON api_keys
                FOR ALL
                USING (user_id = current_setting('app.current_user_id')::uuid)
                WITH CHECK (user_id = current_setting('app.current_user_id')::uuid);
            """,
        ]
    },
    'plans': {
        'enable': True,
        'policies': [
            # Public read for active plans
            """
            CREATE POLICY plans_public_select ON plans
                FOR SELECT
                USING (is_active = true);
            """,
            # Superusers can manage
            """
            CREATE POLICY plans_superuser_all ON plans
                FOR ALL
                USING (current_setting('app.is_superuser')::boolean = true)
                WITH CHECK (current_setting('app.is_superuser')::boolean = true);
            """,
        ]
    },
    'subscriptions': {
        'enable': True,
        'policies': [
            # Users can see their subscriptions
            """
            CREATE POLICY subscriptions_owner_select ON subscriptions
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            # Workspace owners can see workspace subscriptions
            """
            CREATE POLICY subscriptions_workspace_owner ON subscriptions
                FOR SELECT
                USING (
                    workspace_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM workspaces w
                        JOIN workspace_members wm ON wm.workspace_id = w.id
                        WHERE w.id = subscriptions.workspace_id
                        AND wm.user_id = current_setting('app.current_user_id')::uuid
                        AND wm.is_active = true
                        AND wm.role = 'owner'
                    )
                );
            """,
        ]
    },
    'billing_events': {
        'enable': True,
        'policies': [
            # Users can see their billing events
            """
            CREATE POLICY billing_events_owner_select ON billing_events
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
        ]
    },
    'audit_logs': {
        'enable': True,
        'policies': [
            # Users can see their own audit logs
            """
            CREATE POLICY audit_logs_owner_select ON audit_logs
                FOR SELECT
                USING (user_id = current_setting('app.current_user_id')::uuid);
            """,
            # Workspace admins can see workspace audit logs
            """
            CREATE POLICY audit_logs_workspace_admin ON audit_logs
                FOR SELECT
                USING (
                    workspace_id IS NOT NULL AND
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = audit_logs.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
            # Superusers can see all
            """
            CREATE POLICY audit_logs_superuser ON audit_logs
                FOR SELECT
                USING (current_setting('app.is_superuser')::boolean = true);
            """,
        ]
    },
    'invitations': {
        'enable': True,
        'policies': [
            # Invited users can see their invitations
            """
            CREATE POLICY invitations_invitee_select ON invitations
                FOR SELECT
                USING (email = (
                    SELECT email FROM users WHERE id = current_setting('app.current_user_id')::uuid
                ));
            """,
            # Workspace admins can manage invitations
            """
            CREATE POLICY invitations_admin_all ON invitations
                FOR ALL
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = invitations.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = invitations.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
        ]
    },
    'teams': {
        'enable': True,
        'policies': [
            # Team members can see team
            """
            CREATE POLICY teams_member_select ON teams
                FOR SELECT
                USING (
                    EXISTS (
                        SELECT 1 FROM team_members
                        WHERE team_members.team_id = teams.id
                        AND team_members.user_id = current_setting('app.current_user_id')::uuid
                    )
                );
            """,
            # Workspace admins can manage teams
            """
            CREATE POLICY teams_admin_manage ON teams
                FOR ALL
                USING (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = teams.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                )
                WITH CHECK (
                    EXISTS (
                        SELECT 1 FROM workspace_members
                        WHERE workspace_members.workspace_id = teams.workspace_id
                        AND workspace_members.user_id = current_setting('app.current_user_id')::uuid
                        AND workspace_members.is_active = true
                        AND workspace_members.role IN ('owner', 'admin')
                    )
                );
            """,
        ]
    },
}


def upgrade() -> None:
    """Enable RLS and create policies for all tenant tables."""
    for table_name, config in RLS_POLICIES.items():
        if config['enable']:
            # Enable RLS on table
            op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")

            # Create policies
            for policy_sql in config['policies']:
                op.execute(policy_sql)

    # Create helper function for setting RLS context
    op.execute("""
        CREATE OR REPLACE FUNCTION set_rls_context(
            p_user_id uuid,
            p_workspace_id uuid DEFAULT NULL,
            p_is_superuser boolean DEFAULT false
        ) RETURNS void AS $$
        BEGIN
            PERFORM set_config('app.current_user_id', p_user_id::text, false);
            IF p_workspace_id IS NOT NULL THEN
                PERFORM set_config('app.current_workspace_id', p_workspace_id::text, false);
            END IF;
            PERFORM set_config('app.is_superuser', p_is_superuser::text, false);
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)


def downgrade() -> None:
    """Drop RLS policies and disable RLS."""
    for table_name, config in RLS_POLICIES.items():
        if config['enable']:
            # Drop all policies on table
            op.execute(f"""
                DO $$
                DECLARE
                    pol record;
                BEGIN
                    FOR pol IN
                        SELECT policyname
                        FROM pg_policies
                        WHERE tablename = '{table_name}'
                    LOOP
                        EXECUTE format('DROP POLICY %I ON {table_name}', pol.policyname);
                    END LOOP;
                END
                $$;
            """)

            # Disable RLS
            op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY;")

    # Drop helper function
    op.execute("DROP FUNCTION IF EXISTS set_rls_context(uuid, uuid, boolean);")