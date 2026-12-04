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
  s3_key?: string;
  s3_uri?: string;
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
  s3_key?: string;
  s3_uri?: string;
  url?: string;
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
