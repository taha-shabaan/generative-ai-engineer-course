export type ThemeMode = 'dark' | 'light';

export type AgentId =
  | 'general'
  | 'weather'
  | 'email'
  | 'sheets'
  | 'food'
  | 'image'
  | 'coding';

export type RightPanelTab = 'sheets' | 'rag' | 'code';

export type AuthMode = 'public' | 'oauth';

export type ModelTier = 'cloud' | 'local';
export type ModelRuntime = 'ollama' | 'lmstudio' | 'vllm' | 'cloud';
export type LocalRuntimeStatus = 'online' | 'offline' | 'probing';
export type ThreadTimeBucket = 'today' | 'previous7Days';

export type ErrorClass = 'transient' | 'permanent' | 'degraded' | 'fatal';

export interface ModelCapabilities {
  tools: boolean;
  vision: boolean;
  fast: boolean;
  reasoning?: boolean;
}

export interface ModelProfile {
  id: string;
  name: string;
  provider: string;
  tier: ModelTier;
  runtime?: ModelRuntime;
  available: boolean;
  capabilities: ModelCapabilities;
  contextWindow: string;
  badge?: string;
}

export interface GuestSandboxQuota {
  turnsUsed: number;
  turnsLimit: number;
  threadsUsed: number;
  threadsLimit: number;
  windowHours: number;
}

export interface VisitorIdentity {
  ownerType: AuthMode;
  ownerId: string;
  displayName?: string;
  email?: string;
  avatarUrl?: string;
  workspaceConnected?: boolean;
  workspaceScopes?: string[];
  quota: GuestSandboxQuota | null;
}

export interface Artifact {
  id: string;
  kind: 'sheet' | 'rag_doc' | 'code' | 'preview';
  title: string;
  path?: string;
  language?: string;
  content: string;
  s3Key?: string;
  s3Uri?: string;
  url?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  modelId?: string;
  modelName?: string;
  modelTier?: ModelTier;
  latencyMs?: number;
  agentId?: AgentId;
  artifacts?: Artifact[];
}

export interface ThreadRecord {
  id: string;
  title: string;
  isTitleCustom?: boolean;
  agentId: AgentId;
  ownerType: AuthMode;
  ownerId: string;
  isPinned: boolean;
  turnCount: number;
  lastMessagePreview: string;
  messagesLoaded: boolean;
  createdAt: string;
  updatedAt: string;
  mergedFromVisitor?: boolean;
  messages: ChatMessage[];
}

export interface SheetRow {
  id: number;
  service: string;
  category: string;
  monthly: string;
  status: 'Active' | 'Review';
}

export interface RagDoc {
  id: string;
  name: string;
  pages: number;
  chunks: number;
  size: string;
  status: 'indexing' | 'ready' | 'failed';
  active: boolean;
  s3Key?: string;
  s3Uri?: string;
  url?: string;
}

export interface CurrencyAmount {
  rate: number;
  spent: number;
  cap: number;
  remaining: number;
  formattedSpent: string;
  formattedCap: string;
  formattedRemaining: string;
}

export interface BudgetScope {
  spentUsd: number;
  capUsd: number;
  remainingUsd: number;
  percentUsed: number;
  exceeded: boolean;
  currencies: Record<string, CurrencyAmount>;
}

export interface BudgetSnapshot {
  canonicalCurrency: 'USD';
  enabledCurrencies: string[];
  fxRates: Record<string, number>;
  fxSource: 'redis' | 'static_fallback' | string;
  userDaily: BudgetScope;
  userMonthly: BudgetScope;
  globalDaily: BudgetScope;
  globalMonthly: BudgetScope;
}

export interface WorkspaceOAuthStatus {
  connected: boolean;
  mode: 'oauth' | 'sandbox';
  canConnect: boolean;
  scopes: string[];
  expiresAt: string | null;
  connectedEmail: string | null;
}

export interface WorkspaceOAuthConnect {
  authUrl: string;
  state: string;
}

export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
export type RunKind = 'turn' | 'rag_ingest' | 'bulk_email' | 'maintenance';

export interface RunDetail {
  runId: string;
  correlationId: string;
  runKind: RunKind;
  status: RunStatus;
  agentId: string;
  modelId: string;
  threadId: string | null;
  turnId: string | null;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  costUsd: string;
  latencyMs: number | null;
  progress: Record<string, unknown>;
  result: Record<string, unknown>;
  error: {
    code: string;
    message: string;
    errorClass: ErrorClass;
  } | null;
  createdAt: string;
  startedAt: string | null;
  completedAt: string | null;
}

export interface BulkEmailReportResult {
  runId: string;
  mode: 'oauth' | 'sandbox' | string;
  simulated: boolean;
  sentCount: number;
  failedCount: number;
  recipients: string[];
}

export interface CodeArtifactFile {
  id: string;
  path: string;
  label: string;
  language: string;
  kind: 'code' | 'preview';
  code: string;
}

export interface ComposerToggles {
  voiceAutoSpeak: boolean;
  rag: boolean;
  webSearch: boolean;
}
