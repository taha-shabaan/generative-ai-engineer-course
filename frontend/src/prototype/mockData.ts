// Mock Catalog & Per-User Multi-Thread Seed Data for the 9-Agent AI Hub

import {
  CloudSun,
  Mail,
  Table,
  Camera,
  Image as ImageIcon,
  Code2,
} from 'lucide-react';
import type {
  CodeArtifactFile,
  ImageVisionProvider,
  ModelProfile,
  RagDoc,
  SheetRow,
  SpecializedAgent,
  ThreadRecord,
  VectorStoreProvider,
} from './types';

export const VISITOR_ID = 'vis_9f2a4c10';
export const OAUTH_USER_ID = 'usr_taha_google';

export const MODEL_CATALOG: ModelProfile[] = [
  // Cloud Models
  {
    id: 'gemini-2.5-flash',
    label: 'Gemini 2.5 Flash',
    provider: 'Google',
    tier: 'cloud',
    contextWindow: '1M',
    latencyHint: '~0.9s',
    capabilities: { tools: true, vision: true, fast: true },
    description: 'Default low-latency multimodal router across all 9 agents',
  },
  {
    id: 'gemini-2.5-pro',
    label: 'Gemini 2.5 Pro',
    provider: 'Google',
    tier: 'cloud',
    contextWindow: '1M',
    latencyHint: '~2.4s',
    capabilities: { tools: true, vision: true, fast: false, reasoning: true },
    description: 'Deep reasoning for multi-file Coding 09 & Sheets analysis',
  },
  {
    id: 'groq-llama-3.3-70b',
    label: 'Llama 3.3 70B',
    provider: 'Groq',
    tier: 'cloud',
    contextWindow: '128k',
    latencyHint: '~0.4s',
    capabilities: { tools: true, vision: false, fast: true },
    description: 'Ultra-fast Groq LPU inference for tool & text workflows',
  },
  {
    id: 'grok-2',
    label: 'Grok 2',
    provider: 'xAI',
    tier: 'cloud',
    contextWindow: '128k',
    latencyHint: '~1.6s',
    available: true,
    capabilities: { tools: true, vision: true, fast: false },
    description: 'Real-time reasoning & multimodal synthesis via xAI API',
  },
  {
    id: 'openai-gpt-4o',
    label: 'GPT-4o',
    provider: 'OpenAI',
    tier: 'cloud',
    contextWindow: '128k',
    latencyHint: '~1.4s',
    available: true,
    capabilities: { tools: true, vision: true, fast: false },
    description: 'Balanced tool calling, structured cards & plate vision',
  },

  // Local Models (Probed from ENV_LOCAL_LLM_BASE_URL)
  {
    id: 'ollama/qwen2.5:14b',
    label: 'Qwen 2.5 14B',
    provider: 'Ollama',
    tier: 'local',
    runtimeEngine: 'Ollama',
    contextWindow: '32k',
    latencyHint: '~2.8s local',
    capabilities: { tools: true, vision: false, fast: false },
    description: 'Zero-cost private local tool calling & Django DRF code drafting',
  },
  {
    id: 'ollama/llama3.2:3b',
    label: 'Llama 3.2 3B',
    provider: 'Ollama',
    tier: 'local',
    runtimeEngine: 'Ollama',
    contextWindow: '128k',
    latencyHint: '~0.9s local',
    capabilities: { tools: false, vision: false, fast: true },
    description: 'Lightweight text-only local model (great for General / RAG)',
  },
  {
    id: 'ollama/deepseek-r1:8b',
    label: 'DeepSeek-R1 8B',
    provider: 'Ollama',
    tier: 'local',
    runtimeEngine: 'Ollama',
    contextWindow: '64k',
    latencyHint: '~4.1s local',
    capabilities: { tools: false, vision: false, fast: false, reasoning: true },
    description: 'Local chain-of-thought reasoning without external tool calling',
  },
  {
    id: 'lmstudio/qwen2.5-vl:7b',
    label: 'Qwen 2.5 VL 7B',
    provider: 'LM Studio',
    tier: 'local',
    runtimeEngine: 'LM Studio',
    contextWindow: '32k',
    latencyHint: '~3.2s local',
    capabilities: { tools: true, vision: true, fast: false },
    description: 'Local multimodal vision model compatible with Food Vision 04',
  },
  {
    id: 'vllm/qwen2.5-coder:32b',
    label: 'Qwen 2.5 Coder 32B',
    provider: 'vLLM',
    tier: 'local',
    runtimeEngine: 'vLLM',
    contextWindow: '64k',
    latencyHint: '~2.1s local',
    capabilities: { tools: true, vision: false, fast: false, reasoning: true },
    description: 'High-throughput self-hosted GPU cluster model for Coding 09',
  },
];

export const PROVIDER_CATALOG: {
  vectorStore: Array<{ id: VectorStoreProvider; label: string }>;
  visionImage: Array<{ id: ImageVisionProvider; label: string }>;
} = {
  vectorStore: [
    { id: 'pinecone', label: 'Pinecone (Default)' },
    { id: 'pgvector', label: 'Supabase pgvector' },
    { id: 'chroma', label: 'Chroma (Local)' },
  ],
  visionImage: [
    { id: 'gemini-imagen-3', label: 'Gemini Vision + Imagen 3' },
    { id: 'openai-gpt4o-dalle3', label: 'GPT-4o Vision + DALL-E 3' },
  ],
};

export const SPECIALIZED_AGENTS: SpecializedAgent[] = [
  {
    id: 'weather',
    number: '01',
    name: 'Weather AI',
    shortName: 'Weather',
    description: 'Live forecast & climate advice using browser GPS',
    access: 'public',
    icon: CloudSun,
    accent: 'sky',
    autoPanel: null,
    requiresTools: true,
    samplePrompts: [
      'What should I wear in Cairo this evening?',
      'Give me a 3-day wind & UV forecast near my GPS.',
    ],
    voiceTranscript: 'Check the humidity and sunset weather near my current GPS location in Cairo.',
  },
  {
    id: 'email',
    number: '02',
    name: 'Email Report',
    shortName: 'Email Report',
    description: 'Draft & send spreadsheet KPI reports via email',
    access: 'gated',
    icon: Mail,
    accent: 'amber',
    autoPanel: null,
    requiresTools: true,
    samplePrompts: [
      'Summarize Q4 revenue sheet and email exec@company.com.',
      'Draft a weekly KPI digest with top 3 anomalies.',
    ],
    voiceTranscript: 'Draft a Friday executive spreadsheet summary and prepare to send it to the marketing lead.',
  },
  {
    id: 'sheets',
    number: '03',
    name: 'Google Sheets',
    shortName: 'Sheets',
    description: 'Read, analyze & edit private Google Sheets',
    access: 'gated',
    icon: Table,
    accent: 'emerald',
    autoPanel: 'sheets',
    requiresTools: true,
    samplePrompts: [
      'Calculate total monthly AI spend from the active sheet.',
      'Add a new row for Ollama Local Cluster ($0/mo).',
    ],
    voiceTranscript: 'Update the active Google Sheet to flag any item over one hundred dollars.',
  },
  {
    id: 'food',
    number: '04',
    name: 'Food Photo Vision',
    shortName: 'Food Vision',
    description: 'Analyze meal photos with Vision AI for macros',
    access: 'public',
    icon: Camera,
    accent: 'orange',
    autoPanel: null,
    requiresVision: true,
    samplePrompts: [
      'Estimate calories & protein in this attached meal photo.',
      'Suggest a lighter dinner swap under 450 kcal.',
    ],
    voiceTranscript: 'Analyze the nutrition and protein breakdown for the attached grilled chicken bowl photo.',
  },
  {
    id: 'image',
    number: '05',
    name: 'Image Studio',
    shortName: 'Image Gen',
    description: 'Generate studio visuals & thumbnails',
    access: 'gated',
    icon: ImageIcon,
    accent: 'violet',
    autoPanel: null,
    requiresTools: false,
    samplePrompts: [
      'Create a minimalist LinkedIn cover for my 9-Agent AI Hub.',
      'Generate a futuristic glass workspace in Cairo at sunset.',
    ],
    voiceTranscript: 'Generate a sleek isometric illustration of a multi-agent AI dashboard in soft daylight.',
  },
  {
    id: 'coding',
    number: '09',
    name: 'Coding Agent',
    shortName: 'Coding',
    description: 'Write, debug & inspect multi-path code artifacts',
    access: 'public',
    icon: Code2,
    accent: 'cyan',
    autoPanel: 'code',
    requiresTools: true,
    samplePrompts: [
      'Show the Django DRF /api/chat view with model_profile_id.',
      'Write a React hook to probe GET /api/models.',
    ],
    voiceTranscript: 'Refactor the Django DRF chat endpoint to route between Cloud and Local Ollama models.',
  },
];

export const INITIAL_THREAD_RECORDS: ThreadRecord[] = [
  // Public Visitor Threads (persisted under visitor_id until merged on OAuth)
  {
    id: 'thr_vis_weather_cairo',
    ownerType: 'public',
    ownerId: VISITOR_ID,
    agentId: 'weather',
    title: 'Cairo GPS Forecast & Sunset Coat',
    isPinned: true,
    timeBucket: 'today',
    updatedAtLabel: '07:08 AM',
    lastModelId: 'ollama/qwen2.5:14b',
    messages: [
      {
        id: 'w-1',
        role: 'user',
        timestamp: '07:04 AM',
        agentId: 'weather',
        text: 'How is the weather looking near my current GPS location today?',
      },
      {
        id: 'w-2',
        role: 'assistant',
        timestamp: '07:04 AM',
        agentId: 'weather',
        modelProfileId: 'gemini-2.5-flash',
        latencyMs: 840,
        text: 'Using your shared GPS coordinates (30.0444, 31.2357 — Cairo, EG): Expect bright sunshine at 22°C right now, rising to a mild 25°C by 2:00 PM with a light 12 km/h north breeze.',
        meta: {
          weatherCard: {
            city: 'Cairo, Egypt',
            coords: '30.0444, 31.2357',
            temp: '22°C',
            highLow: 'H: 25° / L: 16°',
            condition: 'Clear & Mild',
            humidity: '38%',
            wind: '12 km/h N',
          },
        },
      },
      {
        id: 'w-3',
        role: 'user',
        timestamp: '07:07 AM',
        agentId: 'weather',
        text: 'Switched to local Qwen 2.5 — give me a crisp packing tip for tonight along the Nile.',
      },
      {
        id: 'w-4',
        role: 'assistant',
        timestamp: '07:08 AM',
        agentId: 'weather',
        modelProfileId: 'ollama/qwen2.5:14b',
        latencyMs: 2650,
        text: 'Running locally on Qwen 2.5 14B: Temperature dips quickly to 16°C along the Nile corniche after 6:30 PM with a 12 km/h north breeze. Pack a breathable windbreaker or overshirt.',
      },
    ],
  },
  {
    id: 'thr_vis_food_chicken',
    ownerType: 'public',
    ownerId: VISITOR_ID,
    agentId: 'food',
    title: 'Grilled Chicken Quinoa Macros',
    isPinned: false,
    timeBucket: 'today',
    updatedAtLabel: '06:30 AM',
    lastModelId: 'gemini-2.5-flash',
    messages: [
      {
        id: 'f-1',
        role: 'user',
        timestamp: '06:30 AM',
        agentId: 'food',
        text: 'Analyze this lunch photo and break down the protein and calories.',
        meta: { attachedFood: 'grilled_chicken_quinoa_bowl.jpg' },
      },
      {
        id: 'f-2',
        role: 'assistant',
        timestamp: '06:30 AM',
        agentId: 'food',
        modelProfileId: 'gemini-2.5-flash',
        latencyMs: 1120,
        text: 'Vision AI detected a Grilled Herb Chicken & Quinoa Bowl with roasted sweet potato, avocado slices, and tahini drizzle.',
        meta: {
          nutritionCard: {
            dish: 'Grilled Chicken & Quinoa Power Bowl',
            confidence: '96% Vision Match',
            calories: 540,
            protein: '42g',
            carbs: '48g',
            fat: '19g',
            note: 'High lean protein & complex carbs. Swap half the tahini to save ~65 kcal.',
          },
        },
      },
    ],
  },
  {
    id: 'thr_vis_coding_drf',
    ownerType: 'public',
    ownerId: VISITOR_ID,
    agentId: 'coding',
    title: 'Django DRF /api/chat Multi-Model Router',
    isPinned: false,
    timeBucket: 'previous7Days',
    updatedAtLabel: '2d ago',
    lastModelId: 'groq-llama-3.3-70b',
    messages: [
      {
        id: 'c-1',
        role: 'user',
        timestamp: '2d ago',
        agentId: 'coding',
        text: 'Show me the multi-path Django DRF /api/chat view, React hook, and live UI card preview.',
      },
      {
        id: 'c-2',
        role: 'assistant',
        timestamp: '2d ago',
        agentId: 'coding',
        modelProfileId: 'groq-llama-3.3-70b',
        latencyMs: 430,
        text: 'Generated 3 artifact paths in the Code Workspace on the right (`backend/hub/views.py`, `frontend/src/api/models.ts`, and `preview://agent-telemetry-card`).',
        meta: { panelHint: 'code', badge: '3 Artifact Paths · views.py + 2 more' },
      },
    ],
  },

  // Google OAuth User Threads (includes gated agents + earlier history)
  {
    id: 'thr_auth_sheets_q4',
    ownerType: 'oauth',
    ownerId: OAUTH_USER_ID,
    agentId: 'sheets',
    title: 'Q4 AI Hub Budget Tracker',
    isPinned: true,
    timeBucket: 'today',
    updatedAtLabel: '06:41 AM',
    lastModelId: 'gemini-2.5-pro',
    messages: [
      {
        id: 's-1',
        role: 'user',
        timestamp: '06:41 AM',
        agentId: 'sheets',
        text: 'Load my Q4 AI Hub Budget sheet so I can review API spending.',
      },
      {
        id: 's-2',
        role: 'assistant',
        timestamp: '06:41 AM',
        agentId: 'sheets',
        modelProfileId: 'gemini-2.5-pro',
        latencyMs: 1850,
        text: 'Opened "Q4_AI_Hub_Tracker" in the right-side Workspace Panel. You currently have 4 active rows totaling $104/mo. Switching queries to Local Ollama saves ~40% on inference.',
        meta: { panelHint: 'sheets', badge: 'Synced 4 rows · Google Sheets OAuth' },
      },
    ],
  },
  {
    id: 'thr_auth_email_kpi',
    ownerType: 'oauth',
    ownerId: OAUTH_USER_ID,
    agentId: 'email',
    title: 'Weekly Engineering KPI Digest',
    isPinned: false,
    timeBucket: 'today',
    updatedAtLabel: '06:50 AM',
    lastModelId: 'openai-gpt-4o',
    messages: [
      {
        id: 'e-1',
        role: 'user',
        timestamp: '06:50 AM',
        agentId: 'email',
        text: 'Prepare a concise Q4 spreadsheet report email for the engineering team.',
      },
      {
        id: 'e-2',
        role: 'assistant',
        timestamp: '06:50 AM',
        agentId: 'email',
        modelProfileId: 'openai-gpt-4o',
        latencyMs: 1410,
        text: 'Extracted the key figures from your Q4 Operations sheet and prepared the dispatch below.',
        meta: {
          emailCard: {
            to: 'eng-leads@portfolio-demo.dev',
            subject: 'Weekly AI Hub Metrics — Q4 Snapshot (+18.4% Usage)',
            status: 'Queued via Gmail OAuth',
            highlights: [
              'Total API calls: 12,480 (99.4% success rate)',
              'Cloud vs Local split: 68% Gemini/Groq · 32% Ollama',
              'LLM spend: $34.20 / $100 monthly cap',
            ],
          },
        },
      },
    ],
  },
  {
    id: 'thr_auth_image_hero',
    ownerType: 'oauth',
    ownerId: OAUTH_USER_ID,
    agentId: 'image',
    title: 'LinkedIn Orbital Hub Hero Art',
    isPinned: false,
    timeBucket: 'previous7Days',
    updatedAtLabel: '3d ago',
    lastModelId: 'grok-2',
    messages: [
      {
        id: 'i-1',
        role: 'user',
        timestamp: '3d ago',
        agentId: 'image',
        text: 'Generate a clean editorial hero image for a LinkedIn post announcing my 9-Agent AI Hub.',
      },
      {
        id: 'i-2',
        role: 'assistant',
        timestamp: '3d ago',
        agentId: 'image',
        modelProfileId: 'grok-2',
        latencyMs: 1920,
        text: 'Prompt expanded via Grok 2 and rendered through Gemini Imagen 3 in 16:9.',
        meta: {
          imageCard: {
            title: 'Multi-Agent Orbital Workspace',
            model: 'gemini-imagen-3',
            ratio: '16:9 · 1408×768',
            palette: 'Cobalt / Warm Ivory / Cyan',
          },
        },
      },
    ],
  },
  {
    id: 'thr_auth_general_arch',
    ownerType: 'oauth',
    ownerId: OAUTH_USER_ID,
    agentId: 'general',
    title: 'LangGraph PostgresSaver ADR Review',
    isPinned: false,
    timeBucket: 'previous7Days',
    updatedAtLabel: '5d ago',
    lastModelId: 'vllm/qwen2.5-coder:32b',
    messages: [
      {
        id: 'g-1',
        role: 'assistant',
        timestamp: '5d ago',
        agentId: 'general',
        modelProfileId: 'vllm/qwen2.5-coder:32b',
        latencyMs: 2100,
        text: 'Ready to inspect Supabase Postgres thread ownership (`threads` + `turns` paired 1:1 with LangGraph checkpoints) and Cloud/Local LLM Factory wiring.',
        meta: { badge: 'Hub Router · Architecture Review' },
      },
    ],
  },
];

export const INITIAL_SHEETS_ROWS: SheetRow[] = [
  { id: 1, service: 'Gemini 2.5 Flash API', category: 'LLM / Vision', monthly: '$42', status: 'Active' },
  { id: 2, service: 'Supabase Postgres', category: 'Persistence', monthly: '$19', status: 'Active' },
  { id: 3, service: 'Pinecone RAG Index', category: 'Vector DB', monthly: '$28', status: 'Active' },
  { id: 4, service: 'Tavily Web Search', category: 'Newsletters', monthly: '$15', status: 'Review' },
];

export const INITIAL_RAG_DOCS: RagDoc[] = [
  {
    id: 'doc-101',
    name: 'Django_DRF_Production_Blueprint.pdf',
    pages: 14,
    chunks: 48,
    size: '1.4 MB',
    active: true,
  },
  {
    id: 'doc-102',
    name: 'ADR_0004_LLM_Provider_Factory.md',
    pages: 4,
    chunks: 12,
    size: '42 KB',
    active: true,
  },
];

export const CODE_ARTIFACTS: CodeArtifactFile[] = [
  {
    id: 'drf',
    path: 'backend/hub/views.py',
    label: 'views.py',
    language: 'python',
    kind: 'code',
    code: `@api_view(["POST"])
@throttle_classes([VisitorRateThrottle])
def chat_view(request):
    data = request.data
    thread_id = data["thread_id"]
    agent_id = data.get("agent_id", "general")
    model_profile_id = data.get("model_profile_id", "gemini-2.5-flash")
    toggles = data.get("toggles", {})

    llm = llm_factory.resolve(model_profile_id, agent_id=agent_id)
    result = dispatch_agent(
        thread_id=thread_id,
        agent_id=agent_id,
        llm=llm,
        message=data["message"].strip(),
        use_rag=bool(toggles.get("rag")),
        use_web=bool(toggles.get("webSearch")),
        attachment_ids=data.get("attachment_ids", []),
    )
    return Response({"status": "ok", "model_profile_id": model_profile_id, **result}, status=200)`,
  },
  {
    id: 'react',
    path: 'frontend/src/api/models.ts',
    label: 'models.ts',
    language: 'typescript',
    kind: 'code',
    code: `export async function fetchAvailableModels(): Promise<{
  cloud: ModelProfile[];
  local: ModelProfile[];
  localRuntime: { status: 'online' | 'offline'; cachedSeconds: number };
}> {
  const res = await fetch('/api/models', { credentials: 'include' });
  if (!res.ok) throw new Error(\`HTTP \${res.status}\`);
  return res.json();
}`,
  },
  {
    id: 'preview',
    path: 'preview://agent-telemetry-card',
    label: 'Live Preview',
    language: 'tsx',
    kind: 'preview',
    code: '// Interactive component preview',
  },
];
