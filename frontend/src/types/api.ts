import type {
  AgentId,
  Artifact,
  AuthMode,
  BudgetScope,
  BudgetSnapshot,
  CurrencyAmount,
  ErrorClass,
  ModelCapabilities,
  ModelProfile,
  ModelRuntime,
  ModelTier,
  RagDoc,
  RunDetail,
  RunKind,
  RunStatus,
  SheetRow,
  ThreadRecord,
  VisitorIdentity,
  WorkspaceOAuthConnect,
  WorkspaceOAuthStatus,
} from './domain';

export interface CurrencyAmountDto {
  rate: number;
  spent: number;
  cap: number;
  remaining: number;
  formatted_spent: string;
  formatted_cap: string;
  formatted_remaining: string;
}

export interface BudgetScopeDto {
  spent_usd: number;
  cap_usd: number;
  remaining_usd: number;
  percent_used: number;
  exceeded: boolean;
  currencies: Record<string, CurrencyAmountDto>;
}

export interface BudgetSnapshotDto {
  canonical_currency: 'USD';
  enabled_currencies: string[];
  fx_rates: Record<string, number>;
  fx_source: 'redis' | 'static_fallback' | string;
  user_daily: BudgetScopeDto;
  user_monthly: BudgetScopeDto;
  global_daily: BudgetScopeDto;
  global_monthly: BudgetScopeDto;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  detail?: string;
  id_correlation?: string;
  suggested_fallback_model_id?: string;
  error_class?: ErrorClass;
  retry_after_seconds?: number;
  breached_scope?: string;
  budget?: BudgetSnapshotDto;
}

export interface AuthMeDto {
  owner_type: AuthMode;
  owner_id: string;
  display_name?: string;
  email?: string;
  avatar_url?: string;
  workspace_connected?: boolean;
  workspace_scopes?: string[];
  quota?: {
    turns_used: number;
    turns_limit: number;
    threads_used: number;
    threads_limit: number;
    window_hours: number;
  } | null;
}

export interface WorkspaceOAuthStatusDto {
  connected: boolean;
  mode: 'oauth' | 'sandbox';
  can_connect: boolean;
  scopes: string[];
  expires_at: string | null;
  connected_email: string | null;
}

export interface WorkspaceOAuthConnectDto {
  auth_url: string;
  state: string;
}

export interface ModelProfileDto {
  id: string;
  name: string;
  provider: string;
  tier: ModelTier;
  runtime?: ModelRuntime;
  available?: boolean;
  capabilities: ModelCapabilities;
  context_window: string;
  badge?: string;
}

export interface LocalRuntimeInfoDto {
  status: 'online' | 'offline';
  engine?: string;
  cached_at?: string;
}

export interface ModelsResponseDto {
  cloud: ModelProfileDto[];
  local: ModelProfileDto[];
  local_runtime: LocalRuntimeInfoDto;
}

export interface ModelsCatalog {
  cloud: ModelProfile[];
  local: ModelProfile[];
  localRuntime: {
    status: 'online' | 'offline';
    engine?: string;
    cachedAt?: string;
  };
}

export interface ArtifactDto {
  id: string;
  kind: 'sheet' | 'rag_doc' | 'code' | 'preview';
  title: string;
  path?: string;
  language?: string;
  content: string;
  s3_key?: string;
  s3_uri?: string;
  s3Key?: string;
  s3Uri?: string;
  url?: string;
}

export interface TurnDto {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  model_id?: string;
  model_name?: string;
  model_tier?: ModelTier;
  latency_ms?: number;
  agent_id?: AgentId;
  artifacts?: ArtifactDto[];
}

export interface ThreadDto {
  id: string;
  title: string;
  is_title_custom?: boolean;
  agent_id: AgentId;
  owner_type: AuthMode;
  owner_id: string;
  is_pinned: boolean;
  turn_count?: number;
  last_message_preview?: string;
  created_at: string;
  updated_at: string;
  merged_from_visitor?: boolean;
  turns?: TurnDto[];
}

export interface ThreadsListResponseDto {
  threads: ThreadDto[];
}

export interface ThreadUpdateRequestDto {
  title?: string;
  is_pinned?: boolean;
}

export interface ChatRequestDto {
  thread_id?: string;
  agent_id: AgentId;
  model_id: string;
  message: string;
  toggles: {
    web_search: boolean;
    rag: boolean;
    voice_auto_speak: boolean;
  };
  attachment_ids?: string[];
  location?: {
    latitude: number;
    longitude: number;
  };
}

export type ChatSseEvent =
  | {
      type: 'turn.started';
      thread_id: string;
      turn_id: string;
      id_correlation: string;
    }
  | {
      type: 'token.delta';
      delta: string;
    }
  | {
      type: 'artifact.ready';
      artifact: Artifact;
    }
  | {
      type: 'turn.completed';
      thread_id: string;
      turn: TurnDto;
      refined_title?: string;
    }
  | {
      type: 'turn.failed';
      code: string;
      message: string;
      error_class: ErrorClass;
      suggested_fallback_model_id?: string;
    };

export interface UploadResponseDto {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  s3_key?: string;
  s3_uri?: string;
  url?: string;
}

export interface RagUploadResponseDto {
  id: string;
  name: string;
  pages: number;
  chunks: number;
  size: string;
  status: 'indexing' | 'ready' | 'failed';
  s3_key?: string;
  s3_uri?: string;
  url?: string;
}

export type { RunKind, RunStatus } from './domain';

export interface RunDetailDto {
  run_id: string;
  id_correlation: string;
  run_kind: RunKind;
  status: RunStatus;
  agent_id: string;
  model_id: string;
  thread_id: string | null;
  turn_id: string | null;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: string;
  latency_ms: number | null;
  progress: Record<string, unknown>;
  result: Record<string, unknown>;
  error: {
    code: string;
    message: string;
    error_class: ErrorClass;
  } | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface RagUploadAcceptedDto {
  run_id: string;
  id_correlation: string;
  status: RunStatus;
  run_kind: RunKind;
  poll_url: string;
  document: RagUploadResponseDto;
}

export interface BulkEmailAcceptedDto {
  run_id: string;
  id_correlation: string;
  status: RunStatus;
  run_kind: RunKind;
  poll_url: string;
}

export interface VoiceTranscribeResponseDto {
  transcript: string;
  language?: string;
  duration_ms?: number;
  attachment_id?: string;
  s3_key?: string;
  s3_uri?: string;
  url?: string;
}

export interface SheetsWorkspaceDto {
  sheet_name: string;
  mode: 'oauth' | 'sandbox';
  rows: SheetRow[];
  updated_at?: string;
}

export function mapAuthMeDto(dto: AuthMeDto): VisitorIdentity {
  return {
    ownerType: dto.owner_type,
    ownerId: dto.owner_id,
    displayName: dto.display_name,
    email: dto.email,
    avatarUrl: dto.avatar_url,
    workspaceConnected: dto.workspace_connected ?? false,
    workspaceScopes: dto.workspace_scopes ?? [],
    quota: dto.quota
      ? {
          turnsUsed: dto.quota.turns_used,
          turnsLimit: dto.quota.turns_limit,
          threadsUsed: dto.quota.threads_used,
          threadsLimit: dto.quota.threads_limit,
          windowHours: dto.quota.window_hours,
        }
      : null,
  };
}

export function mapModelProfileDto(dto: ModelProfileDto): ModelProfile {
  return {
    id: dto.id,
    name: dto.name,
    provider: dto.provider,
    tier: dto.tier,
    runtime: dto.runtime,
    available: dto.available ?? true,
    capabilities: dto.capabilities,
    contextWindow: dto.context_window,
    badge: dto.badge,
  };
}

export function mapThreadDto(dto: ThreadDto): ThreadRecord {
  const hasTurns = Array.isArray(dto.turns);
  const messages = (dto.turns ?? []).map((turn) => ({
    id: turn.id,
    role: turn.role,
    content: turn.content,
    timestamp: turn.created_at,
    modelId: turn.model_id,
    modelName: turn.model_name,
    modelTier: turn.model_tier,
    latencyMs: turn.latency_ms,
    agentId: turn.agent_id,
    artifacts: turn.artifacts?.map(mapArtifactDto),
  }));
  return {
    id: dto.id,
    title: dto.title,
    isTitleCustom: dto.is_title_custom,
    agentId: dto.agent_id,
    ownerType: dto.owner_type,
    ownerId: dto.owner_id,
    isPinned: dto.is_pinned,
    turnCount: dto.turn_count ?? messages.length,
    lastMessagePreview: dto.last_message_preview ?? '',
    messagesLoaded: hasTurns,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    mergedFromVisitor: dto.merged_from_visitor,
    messages,
  };
}

export function mapArtifactDto(dto: ArtifactDto): Artifact {
  return {
    id: dto.id,
    kind: dto.kind,
    title: dto.title,
    path: dto.path,
    language: dto.language,
    content: dto.content,
    s3Key: dto.s3Key ?? dto.s3_key,
    s3Uri: dto.s3Uri ?? dto.s3_uri,
    url: dto.url,
  };
}

export function mapRagDocDto(dto: RagUploadResponseDto): RagDoc {
  return {
    id: dto.id,
    name: dto.name,
    pages: dto.pages,
    chunks: dto.chunks,
    size: dto.size,
    status: dto.status,
    active: true,
    s3Key: dto.s3_key,
    s3Uri: dto.s3_uri,
    url: dto.url,
  };
}

function mapCurrencyAmountDto(dto: CurrencyAmountDto): CurrencyAmount {
  return {
    rate: dto.rate,
    spent: dto.spent,
    cap: dto.cap,
    remaining: dto.remaining,
    formattedSpent: dto.formatted_spent,
    formattedCap: dto.formatted_cap,
    formattedRemaining: dto.formatted_remaining,
  };
}

function mapBudgetScopeDto(dto: BudgetScopeDto): BudgetScope {
  const currencies: Record<string, CurrencyAmount> = {};
  for (const [code, amount] of Object.entries(dto.currencies ?? {})) {
    currencies[code] = mapCurrencyAmountDto(amount);
  }
  return {
    spentUsd: dto.spent_usd,
    capUsd: dto.cap_usd,
    remainingUsd: dto.remaining_usd,
    percentUsed: dto.percent_used,
    exceeded: dto.exceeded,
    currencies,
  };
}

export function mapBudgetSnapshotDto(dto: BudgetSnapshotDto): BudgetSnapshot {
  return {
    canonicalCurrency: dto.canonical_currency,
    enabledCurrencies: dto.enabled_currencies,
    fxRates: dto.fx_rates,
    fxSource: dto.fx_source,
    userDaily: mapBudgetScopeDto(dto.user_daily),
    userMonthly: mapBudgetScopeDto(dto.user_monthly),
    globalDaily: mapBudgetScopeDto(dto.global_daily),
    globalMonthly: mapBudgetScopeDto(dto.global_monthly),
  };
}

export function mapWorkspaceOAuthStatusDto(dto: WorkspaceOAuthStatusDto): WorkspaceOAuthStatus {
  return {
    connected: dto.connected,
    mode: dto.mode,
    canConnect: dto.can_connect,
    scopes: dto.scopes,
    expiresAt: dto.expires_at,
    connectedEmail: dto.connected_email,
  };
}

export function mapWorkspaceOAuthConnectDto(dto: WorkspaceOAuthConnectDto): WorkspaceOAuthConnect {
  return {
    authUrl: dto.auth_url,
    state: dto.state,
  };
}

export function mapRunDetailDto(dto: RunDetailDto): RunDetail {
  return {
    runId: dto.run_id,
    correlationId: dto.id_correlation,
    runKind: dto.run_kind,
    status: dto.status,
    agentId: dto.agent_id,
    modelId: dto.model_id,
    threadId: dto.thread_id,
    turnId: dto.turn_id,
    inputTokens: dto.input_tokens,
    outputTokens: dto.output_tokens,
    totalTokens: dto.total_tokens,
    costUsd: dto.cost_usd,
    latencyMs: dto.latency_ms,
    progress: dto.progress,
    result: dto.result,
    error: dto.error
      ? {
          code: dto.error.code,
          message: dto.error.message,
          errorClass: dto.error.error_class,
        }
      : null,
    createdAt: dto.created_at,
    startedAt: dto.started_at,
    completedAt: dto.completed_at,
  };
}
