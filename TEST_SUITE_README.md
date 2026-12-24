# NexaAI Workspace - Comprehensive Test Suite

## Overview

This test suite provides comprehensive testing for the NexaAI Workspace platform, covering backend, frontend, AI/ML components, and end-to-end evaluation.

## Test Structure

```
backend/
├── tests/
│   ├── conftest.py              # Pytest fixtures and configuration
│   ├── pytest.ini               # Pytest configuration
│   ├── unit/                    # Unit tests (isolated, mocked)
│   │   ├── test_auth_service.py
│   │   ├── test_workspace_service.py
│   │   ├── test_chat_service.py
│   │   ├── test_rag_service.py
│   │   ├── test_embedding_service.py
│   │   ├── test_provider_service.py
│   │   ├── test_moderation_service.py
│   │   ├── test_billing_service.py
│   │   ├── test_usage_service.py
│   │   ├── test_security.py
│   │   ├── test_utils.py
│   │   └── test_ingestion.py
│   ├── integration/             # Integration tests (real DB)
│   │   ├── test_auth_flow.py
│   │   ├── test_workspace_flow.py
│   │   ├── test_chat_flow.py
│   │   ├── test_rag_flow.py
│   │   ├── test_file_upload_flow.py
│   │   ├── test_billing_flow.py
│   │   ├── test_rbac.py
│   │   ├── test_tenant_isolation.py
│   │   └── test_usage_limits.py
│   ├── api/                     # API contract tests
│   │   ├── test_auth_api.py
│   │   ├── test_workspace_api.py
│   │   ├── test_chat_api.py
│   │   ├── test_ai_api.py
│   │   ├── test_usage_api.py
│   │   ├── test_billing_api.py
│   │   └── test_admin_api.py
│   └── ai/                      # AI/ML specific tests
│       ├── test_provider_fallback.py
│       ├── test_streaming.py
│       ├── test_tool_calling.py
│       ├── test_rag_retrieval.py
│       ├── test_reranking.py
│       ├── test_citation_tracking.py
│       ├── test_embedding_generation.py
│       └── test_moderation.py

frontend/
├── tests/
│   ├── setup.ts                 # Vitest setup
│   ├── vitest.config.ts         # Vitest configuration
│   ├── unit/                    # Component/hook unit tests
│   │   ├── components/
│   │   ├── hooks/
│   │   │   ├── useChat.test.ts
│   │   │   └── useStream.test.ts
│   │   └── lib/
│   │       └── api.test.ts
│   ├── e2e/                     # Playwright E2E tests
│   │   ├── auth.spec.ts
│   │   ├── workspace.spec.ts
│   │   ├── project.spec.ts
│   │   ├── chat.spec.ts
│   │   ├── rag.spec.ts
│   │   ├── admin.spec.ts
│   │   ├── billing.spec.ts
│   │   └── access-control.spec.ts
│   └── visual/                  # Visual regression tests

backend/eval/
├── run_eval.py                  # Evaluation runner
├── datasets/
│   ├── golden_qa.jsonl          # Golden QA pairs
│   └── edge_cases.jsonl         # Edge case tests
├── metrics/
│   ├── retrieval.py             # Recall@k, MRR, nDCG, Precision@k
│   ├── generation.py            # Faithfulness, Citation Precision, Answer Relevance
│   └── end_to_end.py            # Groundedness, Refusal Accuracy, Hallucination Rate
└── reports/                     # Generated HTML/JSON reports
```

## Running Tests

### Backend Tests

```bash
# All backend tests
cd backend
pytest

# Unit tests only
pytest tests/unit -v

# Integration tests (requires PostgreSQL, Redis, MinIO)
pytest tests/integration -v

# API contract tests
pytest tests/api -v

# AI/ML tests
pytest tests/ai -v

# With coverage
pytest tests/unit --cov=app --cov-report=html

# Property-based tests
pytest tests -k "property" -v

# Mutation testing
mutmut run --paths-to-mutate=app/services
```

### Frontend Tests

```bash
# Unit tests
cd frontend
npm run test

# E2E tests (requires running backend)
npm run test:e2e

# Visual regression tests
npm run test:visual

# With UI
npm run test:ui
```

### AI Evaluation

```bash
cd backend
python eval/run_eval.py --dataset golden_qa --metrics all --model gpt-4
python eval/run_eval.py --dataset edge_cases --metrics all --model gpt-4
```

## CI/CD Pipeline

The CI pipeline (`.github/workflows/ci.yml`) runs:

1. **Backend Tests**
   - Unit tests (parallel)
   - Integration tests (with PostgreSQL, Redis, MinIO)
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

6. **AI Evaluation** (on PRs with `ai-eval` label or scheduled)

## Test Coverage Targets

| Component | Target |
|-----------|--------|
| Backend (unit) | >80% |
| Backend (integration) | >70% |
| Frontend (unit) | >70% |
| Frontend (E2E) | Critical paths |

## Key Testing Patterns

### Unit Tests
- Mock all external dependencies
- Test single functions/classes in isolation
- Use property-based testing for edge cases
- Fast execution (<100ms per test)

### Integration Tests
- Real PostgreSQL, Redis, MinIO via testcontainers
- Test full request/response cycles
- Test database transactions and rollbacks
- Test multi-user scenarios

### API Contract Tests
- Validate request/response schemas
- Test OpenAPI compliance
- Test error response formats
- Test authentication/authorization

### AI/ML Tests
- Provider fallback and resilience
- Streaming response handling
- RAG retrieval quality metrics
- Embedding quality validation
- Moderation accuracy

### E2E Tests
- Critical user flows (auth, chat, RAG)
- Cross-browser testing
- Real backend integration
- Visual regression detection

## Property-Based Testing

Uses Hypothesis for:
- Input validation edge cases
- Mathematical properties (similarity bounds)
- Serialization/deserialization round-trips
- State machine testing

## Mutation Testing

Uses mutmut to verify test quality:
- Mutates service layer code
- Runs unit tests against mutants
- Targets >80% mutation score

## AI Evaluation Framework

Evaluates RAG pipeline on:
- **Retrieval**: Recall@k, MRR, nDCG, Precision@k
- **Generation**: Faithfulness, Citation Precision, Answer Relevance
- **End-to-End**: Groundedness, Refusal Accuracy, Hallucination Rate

Datasets:
- `golden_qa.jsonl`: 15 curated QA pairs with expected citations
- `edge_cases.jsonl`: 20 edge cases (empty, harmful, unanswerable, etc.)

## Visual Regression Testing

Playwright-based visual testing:
- Component-level screenshots
- Cross-browser comparison
- Baseline management
- CI failure on visual diffs

## Test Data Management

- Fixtures in `conftest.py` for reusable test data
- Factory patterns for complex object creation
- Automatic cleanup after each test
- Database transaction rollback for isolation

## Performance Testing

- Load tests for chat streaming
- Concurrent user simulation
- Database query optimization validation
- Memory leak detection

## Debugging Failed Tests

```bash
# Run with more output
pytest tests/unit/test_auth_service.py::TestAuthServiceUnit::test_login_success -vvs

# Debug with pdb
pytest tests/unit/test_auth_service.py -x --pdb

# Run specific marker
pytest -m "integration and not slow"

# Parallel execution
pytest -n auto
```

## Contact

- Email: kdhananjay444@gmail.com
- LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
- GitHub: https://github.com/Dhananjayrv