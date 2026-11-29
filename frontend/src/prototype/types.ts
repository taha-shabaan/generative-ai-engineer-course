// PROTOTYPE TYPES — Slate Shell with Cloud/Local Model Picker & Per-User Thread History

import type { LucideIcon } from 'lucide-react';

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
export type LocalRuntimeStatus = 'online' | 'offline' | 'probing';
export type ThreadTimeBucket = 'today' | 'previous7Days';

export interface ModelCapabilities {
  tools: boolean;
  vision: boolean;
  fast: boolean;
  reasoning?: boolean;
}

export interface ModelProfile {
  id: string;
  label: string;
  provider: string;
  tier: ModelTier;
  runtimeEngine?: 'Ollama' | 'vLLM' | 'LM Studio';
  contextWindow: string;
  latencyHint: string;
  available?: boolean;
  capabilities: ModelCapabilities;
  description: string;
}

export type VectorStoreProvider = 'pinecone' | 'pgvector' | 'chroma';
export type ImageVisionProvider = 'gemini-imagen-3' | 'openai-gpt4o-dalle3';

export interface SpecializedAgent {
  id: Exclude<AgentId, 'general'>;
  number: string;
  name: string;
  shortName: string;
  description: string;
  access: 'public' | 'gated';
  icon: LucideIcon;
  accent: string;
  autoPanel: RightPanelTab | null;
  requiresTools?: boolean;
  requiresVision?: boolean;
  samplePrompts: string[];
  voiceTranscript: string;
}

export interface WeatherCardMeta {
  city: string;
  coords: string;
  temp: string;
  highLow: string;
  condition: string;
  humidity: string;
  wind: string;
}

export interface EmailCardMeta {
  to: string;
  subject: string;
  status: string;
  highlights: string[];
}

export interface NutritionCardMeta {
  dish: string;
  confidence: string;
  calories: number;
  protein: string;
  carbs: string;
  fat: string;
  note: string;
}

export interface ImageCardMeta {
  title: string;
  model: string;
  ratio: string;
  palette: string;
}

export interface MessageMeta {
  badge?: string;
  attachedFood?: string;
  weatherCard?: WeatherCardMeta;
  emailCard?: EmailCardMeta;
  nutritionCard?: NutritionCardMeta;
  imageCard?: ImageCardMeta;
  panelHint?: RightPanelTab;
  webSources?: string[];
  ragSources?: string[];
  voiceReady?: boolean;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  timestamp: string;
  text: string;
  modelProfileId?: string;
  agentId?: AgentId;
  latencyMs?: number;
  meta?: MessageMeta;
}

export interface ThreadRecord {
  id: string;
  ownerType: AuthMode;
  ownerId: string;
  agentId: AgentId;
  title: string;
  isTitleCustom?: boolean;
  isPinned: boolean;
  timeBucket: ThreadTimeBucket;
  updatedAtLabel: string;
  lastModelId: string;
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
  active: boolean;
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

export interface ProviderSelection {
  llm: string;
  vectorStore: VectorStoreProvider;
  visionImage: ImageVisionProvider;
}

export interface VariantTheme {
  mode: ThemeMode;
  isDark: boolean;
  rootBg: string;
  sidebarBg: string;
  headerBg: string;
  composerWrap: string;
  userBubble: string;
  botBubble: string;
  cardSurface: string;
  panelBg: string;
  pillActive: string;
  pillIdle: string;
  mutedText: string;
  headingFont: string;
  sendBtn: string;
  accentText: string;
  popoverBg: string;
  sidebarActiveItem: string;
  sidebarIdleItem: string;
  brandBadge: string;
  avatarBg: string;
  divider: string;
  inputText: string;
  gatingBanner: string;
  attachmentChip: string;
}
