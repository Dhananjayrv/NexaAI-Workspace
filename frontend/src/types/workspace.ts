export interface WorkspacePublic {
  id: string
  name: string
  description?: string
  owner_id: string
  created_at: string
  updated_at: string
  member_count: number
  project_count: number
  is_active: boolean
}

export interface WorkspaceCreate {
  name: string
  description?: string
}

export interface WorkspaceUpdate {
  name?: string
  description?: string
  is_active?: boolean
}

export interface WorkspaceMember {
  id: string
  workspace_id: string
  user_id: string
  role: "owner" | "admin" | "member" | "viewer"
  user: UserPublic
  joined_at: string
}

export interface WorkspaceInvite {
  id: string
  workspace_id: string
  email: string
  role: "admin" | "member" | "viewer"
  invited_by: string
  created_at: string
  expires_at: string
  accepted_at?: string
}

export interface ProjectPublic {
  id: string
  workspace_id: string
  name: string
  description?: string
  owner_id: string
  created_at: string
  updated_at: string
  file_count: number
  conversation_count: number
  api_key_count: number
  is_active: boolean
  settings: ProjectSettings
}

export interface ProjectCreate {
  workspace_id: string
  name: string
  description?: string
}

export interface ProjectUpdate {
  name?: string
  description?: string
  is_active?: boolean
  settings?: Partial<ProjectSettings>
}

export interface ProjectSettings {
  default_model: string
  default_provider: string
  default_temperature: number
  default_max_tokens: number
  system_prompt?: string
  enable_rag: boolean
  rag_top_k: number
  rag_similarity_threshold: number
  enable_streaming: boolean
  max_file_size_mb: number
  allowed_file_types: string[]
}

export interface ProjectFile {
  id: string
  project_id: string
  name: string
  original_name: string
  size: number
  mime_type: string
  url: string
  status: "pending" | "processing" | "completed" | "failed"
  chunk_count: number
  created_at: string
  updated_at: string
}

export interface ProjectApiKey {
  id: string
  project_id: string
  name: string
  key_prefix: string
  key_hash: string
  last_used_at?: string
  expires_at?: string
  created_at: string
  is_active: boolean
}

export interface UserPublic {
  id: string
  email: string
  full_name?: string
  is_active: boolean
  is_superuser: boolean
  created_at: string
  updated_at: string
  avatar_url?: string
}

export interface UserCreate {
  email: string
  full_name: string
  password: string
  is_superuser?: boolean
}

export interface UserUpdate {
  email?: string
  full_name?: string
  is_active?: boolean
  is_superuser?: boolean
  avatar_url?: string
}

export interface ApiKeyCreate {
  name: string
  expires_days?: number
}

export interface ApiKeyResponse {
  id: string
  name: string
  key: string
  key_prefix: string
  created_at: string
  expires_at?: string
}

export interface PaginatedResponse<T> {
  data: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface WorkspaceUsage {
  workspace_id: string
  period_start: string
  period_end: string
  total_tokens: number
  total_cost: number
  total_requests: number
  total_files: number
  total_storage_bytes: number
  by_project: ProjectUsage[]
  by_model: ModelUsage[]
  by_provider: ProviderUsage[]
}

export interface ProjectUsage {
  project_id: string
  project_name: string
  tokens: number
  cost: number
  requests: number
  files: number
  storage_bytes: number
}

export interface ModelUsage {
  model: string
  provider: string
  tokens: number
  cost: number
  requests: number
}

export interface ProviderUsage {
  provider: string
  tokens: number
  cost: number
  requests: number
}

export interface SystemHealth {
  status: "healthy" | "degraded" | "unhealthy"
  services: ServiceHealth[]
  timestamp: string
}

export interface ServiceHealth {
  name: string
  status: "healthy" | "degraded" | "unhealthy"
  latency_ms: number
  last_check: string
  details?: Record<string, unknown>
}

export interface AuditLog {
  id: string
  user_id?: string
  workspace_id?: string
  project_id?: string
  action: string
  resource_type: string
  resource_id?: string
  details: Record<string, unknown>
  ip_address?: string
  user_agent?: string
  created_at: string
}