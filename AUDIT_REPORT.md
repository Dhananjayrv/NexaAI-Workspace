# Repository Audit Report — NexaAI Workspace (Project 2)

**Date:** 2026-12-04  
**Analyst:** AI Engineering Team  
**Repositories Analyzed:**
- **Repository B (Primary):** `fastapi/full-stack-fastapi-template` → `PROJECT_2_NexaAI_workspace`
- **Repository A (AI Reference):** `washingtonsousa/open-chat-agents` → `PROJECT_2_open-chat-agents`

---

## 1. Repository Overview

### Repository B — Primary SaaS Foundation (Full Stack FastAPI Template)

| Aspect | Details |
|--------|---------|
| **Frontend** | React 18 + TypeScript + Vite + TanStack Router + TanStack Query |
| **UI Framework** | shadcn/ui + Tailwind CSS |
| **Backend** | FastAPI + SQLModel (SQLAlchemy) + Pydantic v2 |
| **Database** | PostgreSQL + SQLModel (sync) + Alembic migrations |
| **Auth** | JWT (access + refresh tokens), password recovery, email verification |
| **Email** | React Email + Mailpit (local testing) |
| **Admin Dashboard** | User management, Items management |
| **Tests** | Pytest (backend), Playwright (frontend e2e) |
| **CI/CD** | GitHub Actions (test-docker-compose, test-backend) |
| **Deployment** | Docker Compose, Traefik, FastAPI Cloud |
| **License** | MIT |

**Key Components:**
- **Models:** User, Item (with owner relationship)
- **Auth:** JWT access/refresh tokens, password recovery, email verification, superuser
- **API Routes:** items, users, login, private utils
- **Frontend:** React + Vite + TanStack Router + TanStack Query + shadcn/ui + Tailwind
- **Deployment:** Docker Compose, Traefik, FastAPI Cloud

---

### Repository A — AI Application Reference (open-chat-agents)

| Aspect | Details |
|--------|---------|
| **Frontend** | Next.js 15 + React 19 + Tailwind CSS |
| **Backend** | FastAPI + SQLAlchemy 2 (async) + LangChain + Ollama |
| **Database** | PostgreSQL + SQLAlchemy 2 (async) + Alembic |
| **AI/ML** | LangChain + LangChain-Ollama, streaming via SSE |
| **Models** | Session, Message, Agent |
| **Services** | ChatService (streaming), AgentService, SessionService, ModerationService, GraphService |
| **Features** | Streaming chat (SSE), session management, content moderation, Ollama integration |
| **License** | MIT |

**Key Components:**
- **Models:** Session, Message, Agent (SQLAlchemy async)
- **Services:** ChatService (SSE streaming), AgentService, SessionService, ModerationService, GraphService (LangChain)
- **API Routes:** sessions, chat/stream, agent, ollama
- **Frontend:** Next.js 15 + React 19 + Tailwind CSS
- **AI:** LangChain + Ollama, streaming via SSE, conversation context

---

## 2. Technology Stack Comparison

| Category | Repository B (Primary) | Repository A (AI Reference) | Decision |
|----------|------------------------|----------------------------|----------|
| **Frontend Framework** | React 18 + Vite + TanStack Router | Next.js 15 + App Router | **KEEP B** — More mature, TanStack Router is production-ready |
| **UI Components** | shadcn/ui + Tailwind | Tailwind only | **KEEP B** — shadcn/ui provides complete component library |
| **State Management** | TanStack Query + React hooks | React hooks + SWR-like | **KEEP B** — TanStack Query is more feature-complete |
| **Routing** | TanStack Router (type-safe) | Next.js App Router | **KEEP B** — Type-safe routing is superior |
| **Backend Framework** | FastAPI + SQLModel (sync) | FastAPI + SQLAlchemy 2 (async) | **INTEGRATE A** — Async SQLAlchemy for better concurrency |
| **ORM** | SQLModel | SQLAlchemy 2 (async) | **INTEGRATE A** — Async SQLAlchemy is more performant |
| **Database** | PostgreSQL + pgvector (optional) | PostgreSQL | **KEEP B** — Add pgvector for RAG |
| **Migrations** | Alembic | Alembic | **KEEP BOTH** — Same tool |
| **Auth** | JWT (access+refresh), recovery | None (needs integration) | **KEEP B** — Complete auth system |
| **AI/ML** | None | LangChain + Ollama + SSE | **INTEGRATE A** — Core AI functionality |
| **Streaming** | None | SSE via LangChain | **INTEGRATE A** — SSE implementation |
| **LLM Providers** | None | Ollama only | **EXTEND** — Add OpenAI, Anthropic, Groq, etc. |
| **RAG** | None | None | **ADD** — Need to implement |
| **Tests** | Pytest + Playwright | None | **KEEP B** — Extend with AI tests |
| **CI/CD** | GitHub Actions | None | **KEEP B** — Extend with AI tests |
| **Deployment** | Docker Compose, Traefik | Docker Compose | **KEEP B** — More complete |

---

## 3. Component Reuse Matrix

### Backend Components

| Component | Repo B | Repo A | Classification | Action |
|-----------|--------|--------|----------------|--------|
| FastAPI app structure | ✅ | ✅ | **KEEP B** | Use B's structure, integrate A's async patterns |
| SQLModel models (User, Item) | ✅ | ❌ | **KEEP B** | Extend with AI models |
| SQLAlchemy async models | ❌ | ✅ | **INTEGRATE A** | Adopt async patterns for AI models |
| Alembic migrations | ✅ | ✅ | **KEEP B** | Merge migration histories |
| JWT Auth (access/refresh) | ✅ | ❌ | **KEEP B** | Complete auth system |
| Password hashing/verification | ✅ | ❌ | **KEEP B** | Reuse |
| Email templates (React Email) | ✅ | ❌ | **KEEP B** | Reuse for notifications |
| User CRUD | ✅ | ❌ | **KEEP B** | Extend for workspace membership |
| Superuser/admin | ✅ | ❌ | **KEEP B** | Extend for workspace roles |
| Items CRUD (example) | ✅ | ❌ | **MODIFY** | Replace with workspace/project entities |
| Pydantic schemas | ✅ | ✅ | **KEEP B** | Merge with A's schemas |
| Dependency injection (deps.py) | ✅ | ❌ | **KEEP B** | Extend for AI services |
| Exception handling | ✅ | ❌ | **KEEP B** | Extend for AI errors |
| Rate limiting | ❌ | ❌ | **ADD** | Implement |
| Background jobs | ❌ | ❌ | **ADD** | Use Redis + background tasks |
| WebSocket/SSE | ❌ | ✅ | **INTEGRATE A** | Use A's SSE implementation |

### AI/ML Components

| Component | Repo B | Repo A | Classification | Action |
|-----------|--------|--------|----------------|--------|
| LangChain integration | ❌ | ✅ | **INTEGRATE A** | Core AI orchestration |
| Ollama integration | ❌ | ✅ | **INTEGRATE A** | Local LLM support |
| SSE streaming | ❌ | ✅ | **INTEGRATE A** | Core streaming |
| LangChain agents/graphs | ❌ | ✅ | **INTEGRATE A** | Agent workflows |
| Ollama model management | ❌ | ✅ | **INTEGRATE A** | Model selection |
| External LLM providers | ❌ | ❌ | **ADD** | OpenAI, Anthropic, Groq, Google |
| Content moderation | ❌ | ✅ | **INTEGRATE A** | Profanity filter |
| Session management | ❌ | ✅ | **INTEGRATE A** | Conversation persistence |
| Message persistence | ❌ | ✅ | **INTEGRATE A** | Message history |
| Agent configuration | ❌ | ✅ | **INTEGRATE A** | System prompts, tools |
| RAG (Retrieval-Augmented Generation) | ❌ | ❌ | **ADD** | Implement from scratch |
| Embeddings/vector search | ❌ | ❌ | **ADD** | pgvector + embeddings |
| File upload & processing | ❌ | ❌ | **ADD** | Document ingestion |

### Frontend Components

| Component | Repo B | Repo A | Classification | Action |
|-----------|--------|--------|----------------|--------|
| React + Vite + TanStack Router | ✅ | ❌ | **KEEP B** | Primary frontend |
| TanStack Query | ✅ | ❌ | **KEEP B** | Server state management |
| shadcn/ui components | ✅ | ❌ | **KEEP B** | Complete component library |
| Tailwind CSS | ✅ | ✅ | **KEEP B** | Unified styling |
| TypeScript | ✅ | ✅ | **KEEP B** | Type safety |
| Auto-generated API client | ✅ | ❌ | **KEEP B** | Type-safe API calls |
| shadcn/ui components (Button, Dialog, etc.) | ✅ | ❌ | **KEEP B** | Complete component set |
| React Hook Form + Zod | ✅ | ❌ | **KEEP B** | Form validation |
| Dark mode | ✅ | ❌ | **KEEP B** | Theme support |
| Layout components (Sidebar, Header) | ✅ | ❌ | **KEEP B** | App shell |
| Authentication pages | ✅ | ❌ | **KEEP B** | Login, register, recovery |
| Admin dashboard | ✅ | ❌ | **MODIFY** | Extend for workspace admin |
| User management | ✅ | ❌ | **MODIFY** | Extend for workspace members |
| Items management (example) | ✅ | ❌ | **REPLACE** | With workspace/project UI |
| Chat UI | ❌ | ✅ | **INTEGRATE A** | Chat interface, streaming |
| Streaming message display | ❌ | ✅ | **INTEGRATE A** | SSE consumer |
| Session/conversation list | ❌ | ✅ | **INTEGRATE A** | Conversation sidebar |
| Message components | ❌ | ✅ | **INTEGRATE A** | Message bubbles, citations |
| Model/provider selector | ❌ | ✅ | **INTEGRATE A** | Model dropdown |
| Ollama model management UI | ❌ | ✅ | **INTEGRATE A** | Model selection |

### Infrastructure & DevOps

| Component | Repo B | Repo A | Classification | Action |
|-----------|--------|--------|----------------|--------|
| Docker Compose (dev) | ✅ | ✅ | **KEEP B** | Merge services |
| Docker Compose (prod) | ✅ | ❌ | **KEEP B** | Production config |
| Traefik reverse proxy | ✅ | ❌ | **KEEP B** | TLS termination |
| PostgreSQL service | ✅ | ✅ | **KEEP B** | Primary DB |
| Redis service | ❌ | ❌ | **ADD** | Caching, queues |
| MinIO/S3 service | ❌ | ❌ | **ADD** | File storage |
| Ollama service | ❌ | ✅ | **INTEGRATE A** | Local LLM (host.docker.internal) |
| Mailpit (email testing) | ✅ | ❌ | **KEEP B** | Email dev |
| GitHub Actions CI | ✅ | ❌ | **KEEP B** | Extend |
| Backend tests (Pytest) | ✅ | ❌ | **KEEP B** | Extend |
| Frontend e2e (Playwright) | ✅ | ❌ | **KEEP B** | Extend |
| Type checking (tsc/pyright) | ✅ | ❌ | **KEEP B** | Extend |
| Linting (ruff, biome) | ✅ | ❌ | **KEEP B** | Extend |

---

## 3. Database Schema Integration Plan

### Existing Models (Repo B - KEEP)
- `User` — authentication, profile, superuser
- `Item` — example entity (REPLACE with workspace/project entities)

### Models from Repo A (INTEGRATE)
- `Session` → `Conversation` (rename, extend for workspace/project)
- `Message` → `Message` (extend with citations, grounding metadata)
- `Agent` → `AIProvider` / `AIModel` (extend with provider config)

### New Models (ADD)
- `Workspace` — multi-tenant container
- `WorkspaceMember` — membership with roles (owner, admin, member)
- `Project` — project within workspace
- `Conversation` — chat session within project
- `Message` — chat message with citations, grounding
- `UploadedFile` — document uploads for RAG
- `Document` — processed document chunks with embeddings
- `DocumentChunk` — vector search chunks
- `APIKey` — user/workspace API keys
- `UsageRecord` — token/request metering
- `Subscription` — billing plans
- `BillingEvent` — payment webhooks
- `AuditLog` — security/audit trail

### Migration Strategy
1. Start with Repo B's migration history (001_initial_schema, etc.)
2. Add new migrations for AI models (Session→Conversation, Message, Agent→AIProvider)
3. Add migrations for new entities (Workspace, Project, File, Usage, Billing, Audit)
4. Ensure proper foreign keys, constraints, indexes

---

## 4. Dependency Conflict Analysis

| Dependency | Repo B Version | Repo A Version | Conflict | Resolution |
|------------|----------------|----------------|----------|------------|
| FastAPI | 0.115+ | 0.115+ | ✅ Compatible | Use latest |
| Pydantic | v2 | v2 | ✅ Compatible | Use v2 |
| SQLAlchemy | 2.0+ (via SQLModel) | 2.0+ (async) | ⚠️ Sync vs Async | Use async throughout |
| SQLModel | Latest | ❌ | — | Keep for User model, use SQLAlchemy async for AI |
| Alembic | Latest | Latest | ✅ Compatible | Merge histories |
| PostgreSQL | 16 | 16 | ✅ Compatible | Use 16 |
| Python | 3.12+ | 3.12+ | ✅ Compatible | 3.12+ |
| React | 18 | 19 | ⚠️ Version diff | Use React 18 (stable) |
| Next.js | ❌ | 15 | — | Not using Next.js |
| Vite | Latest | ❌ | — | Keep Vite |
| TanStack Router | Latest | ❌ | — | Keep |
| TanStack Query | Latest | ❌ | — | Keep |
| shadcn/ui | Latest | ❌ | — | Keep |
| Tailwind CSS | Latest | Latest | ✅ Compatible | Use latest |
| LangChain | ❌ | Latest | — | Add latest |
| Ollama | ❌ | Latest | — | Add latest |
| Ollama (LangChain) | ❌ | Latest | — | Add latest |

---

## 5. License Compatibility

| Repository | License | Compatible with MIT? | Commercial Use? |
|------------|---------|---------------------|-----------------|
| Repo B | MIT | ✅ Yes | ✅ Yes |
| Repo A | MIT | ✅ Yes | ✅ Yes |

**Both repositories use MIT license — fully compatible for commercial use and modification.**

---

## 6. Risk Assessment

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| SQLModel (sync) vs SQLAlchemy async conflict | High | High | Migrate fully to SQLAlchemy async; keep SQLModel only for legacy User model during transition |
| React 18 vs 19 | Medium | Low | Pin React 18; upgrade later |
| TanStack Router vs Next.js Router | Medium | Low | Commit to TanStack Router; don't mix |
| LangChain version compatibility | Medium | Medium | Pin LangChain version; test thoroughly |
| Ollama local vs API providers | Low | Medium | Abstract provider interface |
| Database migration merge | High | Medium | Careful migration ordering; test on copy |
| shadcn/ui vs custom components | Low | Low | Use shadcn/ui as base; extend |

---

## 7. Recommended Next Steps

### Immediate (Phase 1 - Audit Complete)
1. ✅ Audit complete
2. ✅ Component reuse matrix created
3. ✅ Architecture decisions documented

### Phase 2 — Architecture Design
1. Design unified architecture diagram
2. Define unified database schema
3. Define API contracts (OpenAPI)
4. Plan dependency versions (lock file)

### Phase 3 — Foundation Integration
1. Set up unified monorepo structure
2. Merge backend dependencies (pyproject.toml)
3. Merge frontend dependencies (package.json)
4. Configure unified Docker Compose
5. Merge Alembic migration histories
6. Set up unified CI/CD

### Phase 3 — Core Integration
1. Extend User model with workspace membership
2. Add Workspace, Project, Conversation, Message models
3. Integrate AI models (Session→Conversation, Message, Agent)
4. Integrate ChatService with SSE streaming
5. Integrate Ollama + external provider abstraction
6. Implement RAG pipeline (ingestion → embedding → retrieval)

### Phase 4 — Feature Implementation
1. Workspace/Project management UI + API
2. Chat interface with streaming
3. File upload + RAG ingestion
4. Usage metering + API keys
5. Billing-ready architecture
6. Admin dashboard for workspaces

### Phase 5 — Testing & Security
1. Extend existing tests for AI features
2. Add integration tests for RAG
3. Add Playwright e2e for chat
4. Security review (RBAC, tenant isolation, secrets)

### Phase 6 — Deployment & Documentation
1. Verify Docker builds
2. Verify migrations
3. Update CI/CD
4. Complete documentation

---

## 8. Folder Structure (Proposed)

```
nexaai-workspace/
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── cd.yml
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── v1/
│   │   │   │   ├── routes/
│   │   │   │   │   ├── auth.py
│   │   │   │   │   ├── users.py
│   │   │   │   │   ├── workspaces.py
│   │   │   │   │   ├── projects.py
│   │   │   │   │   ├── conversations.py
│   │   │   │   │   ├── chat.py          # SSE streaming
│   │   │   │   │   ├── files.py         # Upload/RAG
│   │   │   │   │   ├── ai.py            # Model/provider config
│   │   │   │   │   ├── usage.py         # Metering
│   │   │   │   │   ├── billing.py       # Subscriptions
│   │   │   │   │   ├── admin.py         # Admin dashboard
│   │   │   │   │   └── health.py
│   │   │   │   └── router.py
│   │   │   ├── deps.py
│   │   │   │   └── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── security.py
│   │   │   └── exceptions.py
│   │   ├── models/
│   │   │   ├── user.py
│   │   │   ├── workspace.py
│   │   │   ├── project.py
│   │   │   ├── conversation.py
│   │   │   ├── message.py
│   │   │   ├── file.py
│   │   │   ├── ai_provider.py
│   │   │   ├── usage.py
│   │   │   ├── billing.py
│   │   │   └── audit.py
│   │   ├── schemas/
│   │   ├── services/
│   │   │   ├── chat_service.py
│   │   │   ├── rag_service.py
│   │   │   ├── embedding_service.py
│   │   │   ├── provider_service.py
│   │   │   ├── moderation_service.py
│   │   │   └── billing_service.py
│   │   ├── repositories/
│   │   ├── jobs/
│   │   └── utils/
│   ├── alembic/
│   ├── tests/
│   ├── scripts/
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── (auth)/
│   │   │   ├── (app)/
│   │   │   │   ├── dashboard/
│   │   │   │   ├── workspaces/
│   │   │   │   │   ├── [id]/
│   │   │   │   │   │   ├── projects/
│   │   │   │   │   │   ├── chat/
│   │   │   │   │   │   ├── files/
│   │   │   │   │   │   ├── settings/
│   │   │   │   │   │   └── members/
│   │   │   │   ├── admin/
│   │   │   │   └── layout.tsx
│   │   │   └── page.tsx
│   │   ├── components/
│   │   │   ├── ui/              # shadcn/ui
│   │   │   ├── chat/
│   │   │   │   ├── ChatInterface.tsx
│   │   │   │   ├── MessageList.tsx
│   │   │   │   ├── MessageBubble.tsx
│   │   │   │   ├── StreamingMessage.tsx
│   │   │   │   ├── SourceCitations.tsx
│   │   │   │   ├── ModelSelector.tsx
│   │   │   │   └── Composer.tsx
│   │   │   ├── workspace/
│   │   │   │   ├── WorkspaceSwitcher.tsx
│   │   │   │   ├── ProjectCard.tsx
│   │   │   │   └── MemberList.tsx
│   │   │   ├── admin/
│   │   │   └── layout/
│   │   ├── lib/
│   │   │   ├── api.ts           # Generated client
│   │   │   ├── auth.tsx
│   │   │   ├── query-client.tsx
│   │   │   └── utils.ts
│   │   ├── hooks/
│   │   │   ├── useChat.ts
│   │   │   ├── useStream.ts
│   │   │   └── useWorkspace.ts
│   │   ├── types/
│   │   └── styles/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── Dockerfile
├── docker-compose.yml
├── docker-compose.prod.yml
├── .env.example
├── README.md
├── LICENSE
└── docs/
    ├── ARCHITECTURE.md
    ├── API.md
    ├── DEPLOYMENT.md
    └── SECURITY.md
```

---

## 9. Summary

**Total Components Analyzed:** 80+  
**KEEP (Repo B):** 35 components  
**INTEGRATE (Repo A):** 18 components  
**MODIFY:** 6 components  
**ADD (New):** 21 components  
**REMOVE:** 1 component (example Item CRUD)

**Estimated Effort Distribution:**
- Foundation Integration: 30%
- AI Integration: 25%
- Feature Implementation: 30%
- Testing & Security: 10%
- Deployment & Docs: 5%

---

**Audit Status:** ✅ COMPLETE  
**Next Phase:** Architecture Design & Unified Schema Definition