# NexaAI Workspace - Frontend

A modern, AI-powered workspace frontend built with React 18, Vite, TanStack Router, TanStack Query, and shadcn/ui.

## Features

- **Modern Tech Stack**: React 18 + Vite + TypeScript
- **Routing**: TanStack Router with file-based routing and auto-generated route tree
- **State Management**: TanStack Query for server state, React Context for auth
- **UI Components**: Complete shadcn/ui component library with Tailwind CSS
- **AI Chat Interface**: Streaming chat with SSE, markdown rendering, citations
- **Workspace Management**: Multi-workspace, multi-project support
- **Admin Dashboard**: User management, workspace management, audit logs, system health
- **Authentication**: Login, register, password reset, email verification, 2FA
- **Real-time**: SSE streaming for chat responses
- **File Management**: Document upload for RAG

## Project Structure

```
frontend/
├── src/
│   ├── components/
│   │   ├── ui/              # shadcn/ui components
│   │   ├── chat/            # Chat interface components
│   │   ├── workspace/       # Workspace/project components
│   │   ├── layout/          # Layout components (sidebar, header)
│   │   ├── forms/           # Form components
│   │   └── data-display/    # Data display components
│   ├── routes/
│   │   ├── (auth)/          # Authentication routes
│   │   └── (app)/           # Authenticated app routes
│   │       ├── admin/       # Admin dashboard
│   │       └── workspaces/  # Workspace/project routes
│   ├── lib/
│   │   ├── api.ts           # API client wrapper
│   │   ├── auth.tsx         # Auth context
│   │   ├── query-client.tsx # TanStack Query provider
│   │   ├── hooks/           # Custom hooks
│   │   └── utils.ts         # Utility functions
│   ├── hooks/               # Shared hooks
│   ├── types/               # TypeScript types
│   ├── main.tsx             # Entry point
│   └── index.css            # Global styles
├── public/                  # Static assets
├── tests/                   # E2E tests
└── package.json
```

## Getting Started

### Prerequisites

- Node.js 20+
- npm or yarn

### Installation

```bash
cd frontend
npm install
```

### Development

```bash
npm run dev
```

The app will be available at `http://localhost:5173`

### Build

```bash
npm run build
```

### Generate API Client

```bash
npm run generate-client
```

### Linting

```bash
npm run lint
```

### Testing

```bash
npm run test
npm run test:ui
```

## Environment Variables

Create a `.env` file based on `.env.example`:

```env
VITE_API_URL=http://localhost:8000
VITE_ENABLE_ANALYTICS=false
VITE_ENABLE_DEBUG=false
```

## Key Components

### Chat Interface

The chat interface (`src/components/chat/`) includes:
- `ChatInterface.tsx` - Main chat container
- `MessageList.tsx` - Virtualized message list
- `MessageBubble.tsx` - User/assistant messages with citations
- `StreamingMessage.tsx` - SSE streaming display
- `SourceCitations.tsx` - Clickable citation cards
- `ModelSelector.tsx` - Provider/model dropdown
- `Composer.tsx` - Input with file upload, send
- `ConversationSidebar.tsx` - Conversation history sidebar

### Workspace Management

- `WorkspaceSwitcher.tsx` - Workspace selector in sidebar
- `ProjectCard.tsx` - Project display card
- `MemberList.tsx` - Member management with roles

### Admin Dashboard

- User management with CRUD operations
- Workspace management
- Audit logs with filtering
- System health monitoring

## API Integration

The frontend uses an auto-generated API client from the backend's OpenAPI specification. The client is generated using `@hey-api/openapi-ts` and provides type-safe access to all backend endpoints.

## Authentication

Authentication is handled via JWT tokens stored in localStorage. The `AuthProvider` manages:
- User session state
- Login/logout
- Token refresh
- Protected route guards

## Styling

Uses Tailwind CSS v4 with shadcn/ui design system. Custom theme configuration in `tailwind.config.ts` and CSS variables in `src/index.css`.

## Contact

- Email: kdhananjay444@gmail.com
- LinkedIn: https://www.linkedin.com/in/dhananjay-kumar-singh-1b2688236/
- GitHub: https://github.com/Dhananjayrv