# NexaAI Workspace - Test Suite Summary

## Overview
This document summarizes all test files created for the NexaAI Workspace comprehensive test suite.

## Backend Tests (`backend/tests/`)

### Configuration & Fixtures
| File | Description |
|------|-------------|
| `conftest.py` | Comprehensive pytest fixtures: async DB, test client, auth helpers, mock providers, testcontainers integration |
| `pytest.ini` | Pytest configuration with markers, coverage settings, mutation testing config |

### Unit Tests (`backend/tests/unit/`)
| File | Description |
|------|-------------|
| `test_auth_service.py` | AuthService: registration, login, tokens, 2FA, password reset, property-based tests |
| `test_workspace_service.py` | WorkspaceService: CRUD, members, permissions, settings, property-based tests |
| `test_chat_service.py` | ChatService: completions, streaming, conversations, messages, tools, property-based tests |
| `test_rag_service.py` | RAGService: query, ingestion, search, citations, hybrid search, reranking, property-based tests |
| `test_embedding_service.py` | EmbeddingService: generation, similarity, reranking, token counting, property-based tests |
| `test_provider_service.py` | ProviderService: chat, streaming, embeddings, models, health, fallback, property-based tests |
| `test_moderation_service.py` | ModerationService: content moderation, rules, appeals, AI moderation, property-based tests |
| `test_billing_service.py` | BillingService: plans, subscriptions, Stripe, webhooks, proration, property-based tests |
| `test_usage_service.py` | UsageService: recording, API keys, quotas, analytics, costs, property-based tests |
| `test_security.py` | Security utilities: passwords, JWT, API keys, sanitization, rate limiting, property-based tests |
| `test_utils.py` | Utilities: text, dates, files, pagination, validation, chunking, property-based tests |
| `test_ingestion.py` | IngestionPipeline: document types, extraction, chunking, metadata, property-based tests |

### Integration Tests (`backend/tests/integration/`)
| File | Description |
|------|-------------|
| `test_auth_flow.py` | Auth flows: register, login, password reset, 2FA, token refresh, email verification |
| `test_workspace_flow.py` | Workspace CRUD, members, invitations, roles, settings, projects |
| `test_chat_flow.py` | Chat: completions, streaming, conversations, models, history, tokens |
| `test_rag_flow.py` | RAG: upload, ingestion, query, citations, hybrid search, reranking, deletion |
| `test_rbac.py` | Role-based access: owner/admin/member/viewer permissions, cross-workspace isolation |
| `test_tenant_isolation.py` | Multi-tenancy: data isolation, API keys, usage, billing, chat across workspaces |
| `test_billing_flow.py` | Billing: plans, subscriptions, checkout, portal, webhooks, invoices, proration |
| `test_usage_limits.py` | Quotas: API calls, tokens, rate limits, storage, members, projects, period reset |

### API Contract Tests (`backend/tests/api/`)
| File | Description |
|------|-------------|
| `test_auth_api.py` | Auth endpoints: register, login, tokens, 2FA, password reset, validation |
| `test_chat_api.py` | Chat endpoints: completions, streaming, conversations, messages, models |
| `test_ai_api.py` | AI endpoints: chat, embeddings, models, providers, tokens, health |
| `test_moderation_api.py` | Moderation: content check, rules, appeals, logs, stats |

### AI/ML Specific Tests (`backend/tests/ai/`)
| File | Description |
|------|-------------|
| `test_provider_fallback.py` | Provider resilience: fallback, retry, circuit breaker, health checks |
| `test_rag_retrieval.py` | RAG quality: recall@k, MRR, nDCG, precision@k, reranking, citations |

### AI Evaluation Framework (`backend/eval/`)
| File | Description |
|------|-------------|
| `run_eval.py` | Evaluation runner with metrics, datasets, HTML/JSON reports |
| `datasets/golden_qa.jsonl` | 15 curated QA pairs with expected citations |
| `datasets/edge_cases.jsonl` | 20 edge cases (empty, harmful, unanswerable, etc.) |
| `metrics/retrieval.py` | Recall@k, MRR, nDCG, Precision@k, MAP, Hit Rate |
| `metrics/generation.py` | Faithfulness, Citation Precision, Answer Relevance, Fluency, Consistency |
| `metrics/end_to_end.py` | Groundedness, Refusal Accuracy, Hallucination Rate, Completeness, Correctness |

## Frontend Tests (`frontend/tests/`)

### Configuration
| File | Description |
|------|-------------|
| `vitest.config.ts` | Vitest configuration with coverage thresholds |
| `setup.ts` | Test setup: mocks for EventSource, localStorage, fetch, etc. |

### Unit Tests (`frontend/tests/unit/`)
| File | Description |
|------|-------------|
| `hooks/useChat.test.ts` | useChat hook: messages, streaming, errors, retry, model switching |
| `hooks/useStream.test.ts` | useStream hook: SSE connection, messages, reconnection, abort |
| `lib/api.test.ts` | API client: auth, workspaces, projects, chat, RAG, files, billing |
| `components/chat/MessageBubble.test.tsx` | MessageBubble: rendering, citations, markdown, copy, streaming |
| `components/chat/StreamingMessage.test.tsx` | StreamingMessage: animation, cursor, markdown, errors, retry |
| `components/workspace/WorkspaceSwitcher.test.tsx` | WorkspaceSwitcher: dropdown, switching, create/manage, keyboard |

### E2E Tests (`frontend/tests/e2e/`)
| File | Description |
|------|-------------|
| `chat.spec.ts` | Chat: messages, streaming, models, citations, history, conversations |
| `auth.spec.ts` | Auth: login, register, 2FA, password reset, email verification |
| `workspace.spec.ts` | Workspaces: CRUD, members, invitations, settings |
| `project.spec.ts` | Projects: CRUD, settings, deletion |
| `rag.spec.ts` | RAG: upload, ingestion, query, citations |
| `admin.spec.ts` | Admin: dashboard, users, system, audit |
| `billing.spec.ts` | Billing: subscriptions, portal, invoices |
| `access-control.spec.ts` | RBAC: roles, permissions, isolation |

### Visual Tests (`frontend/tests/visual/`)
| File | Description |
|------|-------------|
| (directory) | Visual regression tests with Playwright |

## CI/CD Pipeline (`.github/workflows/ci.yml`)

### Jobs
1. **Backend Tests**
   - Unit tests (parallel)
   - Integration tests (PostgreSQL, Redis, MinIO via services)
   - API contract tests
   - AI/ML tests
   - Property-based tests
   - Mutation tests (scheduled)

2. **Frontend Tests**
   - Unit tests (Vitest)
   - E2E tests (Playwright - Chromium, Firefox, WebKit)
   - Visual regression tests (scheduled)

3. **Code Quality**
   - Linting (Ruff, Biome)
   - Formatting (Black, isort)
   - Type checking (mypy, TypeScript)

4. **Security**
   - Trivy vulnerability scan
   - Bandit (Python)
   - npm audit

5. **Docker Build**
   - Build and smoke test both images

6. **AI Evaluation**
   - Golden QA evaluation (on PR with label or scheduled)
   - Edge cases evaluation
   - Results commented on PR

## Test Coverage Targets

| Component | Target |
|-----------|--------|
| Backend Unit | >80% |
| Backend Integration | >70% |
| Frontend Unit | >70% |
| Frontend E2E | Critical paths |

## Key Features

### Property-Based Testing
- Uses Hypothesis for all services
- Tests mathematical properties (similarity bounds, metric ranges)
- Input validation edge cases
- Serialization round-trips

### Mutation Testing
- Uses mutmut on service layer
- Runs unit tests against mutants
- Targets >80% mutation score

### AI Evaluation
- Golden QA dataset (15 curated pairs)
- Edge cases (20 scenarios)
- Retrieval metrics (Recall@k, MRR, nDCG, Precision@k)
- Generation metrics (Faithfulness, Citation Precision, Answer Relevance)
- End-to-end metrics (Groundedness, Refusal Accuracy, Hallucination Rate)
- HTML/JSON reports with trends

### Multi-Tenancy Testing
- Workspace data isolation
- API key isolation
- Usage tracking isolation
- Billing isolation
- Cross-workspace access prevention

### Streaming Tests
- Character-by-character animation
- Cursor rendering
- Markdown during streaming
- Error handling and retry
- Interruption and resume

## Running Tests

### Backend
```bash
cd backend
pytest                          # All tests
pytest tests/unit -v            # Unit tests
pytest tests/integration -v     # Integration tests
pytest tests/api -v             # API tests
pytest tests/ai -v              # AI tests
pytest --cov=app --cov-report=html  # With coverage
pytest -k "property" -v         # Property-based tests
mutmut run --paths-to-mutate=app/services  # Mutation tests
```

### Frontend
```bash
cd frontend
npm run test              # Unit tests
npm run test:e2e          # E2E tests
npm run test:visual       # Visual tests
npm run test:ui           # With UI
```

### AI Evaluation
```bash
cd backend
python eval/run_eval.py --dataset golden_qa --metrics all --model gpt-4
python eval/run_eval.py --dataset edge_cases --metrics all --model gpt-4
```

## Contact
- Email: kdhananjay444@gmail.com
- LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
- GitHub: https://github.com/Dhananjayrv