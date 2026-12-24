export interface Citation {
  id: string
  document_id: string
  document_name: string
  chunk_index: number
  content: string
  score: number
  metadata?: Record<string, unknown>
}

export interface ChatStreamChunk {
  conversation_id?: string
  message_id?: string
  delta?: string
  citations?: Citation[]
  model?: string
  provider?: string
  tokens_used?: number
  done?: boolean
  error?: string
}

export interface ChatMessage {
  id: string
  conversation_id: string
  role: "user" | "assistant" | "system"
  content: string
  model?: string
  provider?: string
  tokens_used?: number
  citations?: Citation[]
  created_at: string
  updated_at: string
}

export interface ConversationPublic {
  id: string
  project_id: string
  title: string
  created_at: string
  updated_at: string
  message_count: number
  last_message_at?: string
}

export interface ConversationCreate {
  project_id: string
  title: string
}

export interface ConversationUpdate {
  title: string
}

export interface ChatRequest {
  project_id: string
  conversation_id?: string
  message: string
  model?: string
  provider?: string
  temperature?: number
  max_tokens?: number
  stream?: boolean
}

export interface ChatResponse {
  conversation_id: string
  message_id: string
  content: string
  model: string
  provider: string
  tokens_used: number
  citations: Citation[]
  created_at: string
}

export interface ModelInfo {
  id: string
  name: string
  provider: string
  description?: string
  context_window: number
  max_output_tokens: number
  supports_streaming: boolean
  supports_functions: boolean
  supports_vision: boolean
  pricing?: {
    input: number
    output: number
    currency: string
    unit: string
  }
}

export interface ProviderInfo {
  id: string
  name: string
  description?: string
  models: ModelInfo[]
  is_configured: boolean
  api_key_required: boolean
}

export interface UsageMetrics {
  total_tokens: number
  prompt_tokens: number
  completion_tokens: number
  total_cost: number
  currency: string
  period_start: string
  period_end: string
  by_model: Record<string, {
    tokens: number
    cost: number
    requests: number
  }>
  by_provider: Record<string, {
    tokens: number
    cost: number
    requests: number
  }>
}

export interface FileAttachment {
  id: string
  name: string
  size: number
  type: string
  url: string
  uploaded_at: string
}

export interface ChatSettings {
  model: string
  provider: string
  temperature: number
  max_tokens: number
  system_prompt?: string
  top_p?: number
  frequency_penalty?: number
  presence_penalty?: number
}