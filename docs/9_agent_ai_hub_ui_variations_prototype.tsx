import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  Plus,
  Mic,
  MicOff,
  Globe,
  FileText,
  Volume2,
  VolumeX,
  Send,
  Sparkles,
  CloudSun,
  Mail,
  Table,
  Camera,
  Image as ImageIcon,
  Code2,
  Lock,
  Unlock,
  Shield,
  X,
  PanelRight,
  PanelRightClose,
  Copy,
  Check,
  Upload,
  MapPin,
  Menu,
  MessageSquare,
  Terminal,
  Layers,
  Eye,
  RefreshCw,
  User,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Radio,
  Cpu,
  Paperclip,
  Play,
  Wand2,
  ChevronDown,
  ChevronUp,
  RotateCcw,
} from 'lucide-react';

// ============================================================================
// 1. STATIC AGENT CATALOG & INITIAL MOCK DATA (Strictly In-Memory)
// ============================================================================

const VARIANTS = [
  { id: 1, name: 'ChatGPT Slate', short: '1 · Slate', desc: 'Dark minimalist neutral' },
  { id: 2, name: 'Editorial Studio', short: '2 · Editorial', desc: 'Warm daylight serif' },
  { id: 3, name: 'AI Mission Control', short: '3 · Cockpit', desc: 'High-density dev HUD' },
  { id: 4, name: 'Floating Glass Dock', short: '4 · Glass', desc: 'Airy spatial frosted UI' },
];

// The 6 specialized task modes selectable via "+" (plus 'general' default when cleared)
const SPECIALIZED_AGENTS = [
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
    samplePrompts: [
      'Calculate total monthly AI spend from the active sheet.',
      'Add a new row for Gemini Pro API with $45 budget.',
    ],
    voiceTranscript: 'Update the active Google Sheet to flag any item over one hundred dollars.',
  },
  {
    id: 'food',
    number: '04',
    name: 'Food Photo Vision',
    shortName: 'Food Vision',
    description: 'Analyze meal photos with Gemini Vision for macros',
    access: 'public',
    icon: Camera,
    accent: 'orange',
    autoPanel: null,
    samplePrompts: [
      'Estimate calories & protein in this attached meal photo.',
      'Suggest a lighter dinner swap under 450 kcal.',
    ],
    voiceTranscript: 'Analyze the nutrition and protein breakdown for the attached grilled chicken bowl photo.',
  },
  {
    id: 'image',
    number: '05',
    name: 'Gemini Image Gen',
    shortName: 'Image Gen',
    description: 'Generate studio visuals & thumbnails with Gemini',
    access: 'gated',
    icon: ImageIcon,
    accent: 'violet',
    autoPanel: null,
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
    description: 'Write, debug & inspect code artifacts side-by-side',
    access: 'public',
    icon: Code2,
    accent: 'cyan',
    autoPanel: 'code',
    samplePrompts: [
      'Show the Flask /api/chat route with rate limiting.',
      'Write a React hook to call /api/chat with GPS coordinates.',
    ],
    voiceTranscript: 'Refactor the Flask chat endpoint to validate GPS latitude and longitude cleanly.',
  },
];

// All 9 agents listed together (used prominently in Variant 3 Mission Control rail & reference)
const ALL_NINE_CATALOG = [
  { number: '01', id: 'weather', name: 'Weather AI', kind: 'agent', access: 'public', icon: CloudSun },
  { number: '02', id: 'email', name: 'Email Report', kind: 'agent', access: 'gated', icon: Mail },
  { number: '03', id: 'sheets', name: 'Private Sheets', kind: 'agent', access: 'gated', icon: Table },
  { number: '04', id: 'food', name: 'Food Vision', kind: 'agent', access: 'public', icon: Camera },
  { number: '05', id: 'image', name: 'Gemini Image Gen', kind: 'agent', access: 'gated', icon: ImageIcon },
  { number: '06', id: 'voice', name: 'AI Voice (Mic)', kind: 'toggle', access: 'public', icon: Mic },
  { number: '07', id: 'rag', name: 'RAG Doc Chat', kind: 'toggle', access: 'public', icon: FileText },
  { number: '08', id: 'webSearch', name: 'Web & Newsletters', kind: 'toggle', access: 'public', icon: Globe },
  { number: '09', id: 'coding', name: 'AI Coding Agent', kind: 'agent', access: 'public', icon: Code2 },
];

const INITIAL_THREADS = {
  general: [
    {
      id: 'g-1',
      role: 'assistant',
      timestamp: '07:02 AM',
      text: 'Welcome to the 9-Agent AI Hub. Use the "+" button in the composer to lock into a specialized agent (Weather, Sheets, Food Vision, Coding…), or toggle Voice, RAG Docs, and Web Search on or off anytime.',
      meta: { badge: 'Hub Router · Ready' },
    },
  ],
  weather: [
    {
      id: 'w-1',
      role: 'user',
      timestamp: '07:04 AM',
      text: 'How is the weather looking near my current GPS location today?',
    },
    {
      id: 'w-2',
      role: 'assistant',
      timestamp: '07:04 AM',
      text: 'Using your shared GPS coordinates (30.0444, 31.2357 — Cairo, EG): Expect bright sunshine at 22°C right now, rising to a mild 25°C by 2:00 PM with a light 12 km/h north breeze and low 38% humidity. A light jacket will be handy after sunset (16°C).',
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
  ],
  email: [
    {
      id: 'e-1',
      role: 'user',
      timestamp: '06:50 AM',
      text: 'Prepare a concise Q4 spreadsheet report email for the engineering team.',
    },
    {
      id: 'e-2',
      role: 'assistant',
      timestamp: '06:50 AM',
      text: 'I extracted the key figures from your Q4 Operations sheet and prepared the dispatch below. Confirm when you want Flask to trigger SMTP delivery.',
      meta: {
        emailCard: {
          to: 'eng-leads@portfolio-demo.dev',
          subject: 'Weekly AI Hub Metrics — Q4 Snapshot (+18.4% Usage)',
          status: 'Ready to Send (Sandbox)',
          highlights: [
            'Total API calls: 12,480 (99.4% success rate)',
            'Avg latency: 1.8s across LangChain routes',
            'LLM spend: $34.20 / $100 monthly cap',
          ],
        },
      },
    },
  ],
  sheets: [
    {
      id: 's-1',
      role: 'user',
      timestamp: '06:41 AM',
      text: 'Load my Q4 AI Hub Budget sheet so I can review API spending.',
    },
    {
      id: 's-2',
      role: 'assistant',
      timestamp: '06:41 AM',
      text: 'Opened "Q4_AI_Hub_Tracker" in the right-side Workspace Panel. You currently have 4 active rows totaling $167/mo. Click any cell in the panel to edit live or ask me to append a new row.',
      meta: { panelHint: 'sheets', badge: 'Synced 4 rows · Google Sheets OAuth' },
    },
  ],
  food: [
    {
      id: 'f-1',
      role: 'user',
      timestamp: '06:30 AM',
      text: 'Analyze this lunch photo and break down the protein and calories.',
      meta: { attachedFood: 'grilled_chicken_quinoa_bowl.jpg' },
    },
    {
      id: 'f-2',
      role: 'assistant',
      timestamp: '06:30 AM',
      text: 'Gemini Vision detected a Grilled Herb Chicken & Quinoa Bowl with roasted sweet potato, avocado slices, and tahini drizzle. Solid post-workout balance!',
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
  image: [
    {
      id: 'i-1',
      role: 'user',
      timestamp: '06:15 AM',
      text: 'Generate a clean editorial hero image for a LinkedIn post announcing my 9-Agent AI Hub.',
    },
    {
      id: 'i-2',
      role: 'assistant',
      timestamp: '06:15 AM',
      text: 'Here is a 16:9 Gemini Imagen concept designed for crisp contrast in LinkedIn feeds. Toggle Web Search off for faster iterations or ask for a dark cyberpunk remix.',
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
  coding: [
    {
      id: 'c-1',
      role: 'user',
      timestamp: '06:05 AM',
      text: 'Show me the clean Flask /api/chat route structure that handles agent_id, toggles, and optional GPS.',
    },
    {
      id: 'c-2',
      role: 'assistant',
      timestamp: '06:05 AM',
      text: 'I opened the production-ready Flask Blueprint route in the Code Workspace on the right, complete with IP rate limiting, GPS validation, and toggle routing. You can switch between the Flask route and React client hook in the panel.',
      meta: { panelHint: 'code', badge: 'Artifact · app/routes.py' },
    },
  ],
};

const INITIAL_SHEETS_ROWS = [
  { id: 1, service: 'Gemini 2.5 Flash API', category: 'LLM / Vision', monthly: '$42', status: 'Active' },
  { id: 2, service: 'Render Web Service', category: 'Flask Hosting', monthly: '$19', status: 'Active' },
  { id: 3, service: 'Pinecone RAG Index', category: 'Vector DB', monthly: '$28', status: 'Active' },
  { id: 4, service: 'Tavily Web Search', category: 'Newsletters', monthly: '$15', status: 'Review' },
];

const INITIAL_RAG_DOCS = [
  {
    id: 'doc-101',
    name: 'Flask_Production_Blueprint.pdf',
    pages: 14,
    chunks: 48,
    size: '1.4 MB',
    active: true,
  },
  {
    id: 'doc-102',
    name: 'Q4_Sales_And_KPI_Summary.pdf',
    pages: 9,
    chunks: 31,
    size: '890 KB',
    active: true,
  },
];

const CODE_ARTIFACTS = {
  flask: {
    filename: 'app/routes.py',
    language: 'python',
    code: `@api_bp.route("/api/chat", methods=["POST"])
@limiter.limit("10 per minute")
def chat():
    data = request.get_json(silent=True) or {}
    agent_id = data.get("agent_id", "general")
    toggles = data.get("toggles", {})
    location = parse_location(data.get("location"))

    if agent_id in GATED_AGENTS and not current_user_session():
        return jsonify({"error": "Google OAuth required"}), 401

    reply = dispatch_agent(
        agent_id=agent_id,
        message=data["message"].strip(),
        use_rag=bool(toggles.get("rag")),
        use_web=bool(toggles.get("webSearch")),
        attachment_ids=data.get("attachment_ids", []),
        location=location,
    )
    return jsonify({"status": "ok", "response": reply}), 200`,
  },
  react: {
    filename: 'src/api/sendChat.ts',
    language: 'typescript',
    code: `export async function sendHubMessage(payload: {
  agent_id: string;
  message: string;
  toggles: { rag: boolean; webSearch: boolean; voiceAutoSpeak: boolean };
  attachment_ids: string[];
  location?: { lat: number; lon: number } | null;
}) {
  const res = await fetch("/api/chat", {
    method: "POST",
    credentials: "include", // sends HttpOnly OAuth session cookie
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(\`HTTP \${res.status}\`);
  return res.json();
}`,
  },
};

// ============================================================================
// 2. INLINE SVG MOCK VISUALS (Food Photo & Gemini Generated Image)
// ============================================================================

function MockFoodPhotoThumb() {
  return (
    <div className="relative w-24 h-16 rounded-xl overflow-hidden border border-black/10 shrink-0 shadow-sm">
      <svg viewBox="0 0 120 80" className="w-full h-full">
        <defs>
          <linearGradient id="bowlBg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#fef3c7" />
            <stop offset="100%" stopColor="#fed7aa" />
          </linearGradient>
        </defs>
        <rect width="120" height="80" fill="url(#bowlBg)" />
        <circle cx="60" cy="42" r="30" fill="#ffffff" stroke="#d6d3d1" strokeWidth="2.5" />
        <circle cx="60" cy="42" r="24" fill="#f5e6c8" />
        {/* Avocado */}
        <ellipse cx="45" cy="37" rx="9" ry="6" fill="#65a30d" transform="rotate(-20 45 37)" />
        <ellipse cx="46" cy="37" rx="5" ry="3" fill="#bef264" transform="rotate(-20 46 37)" />
        {/* Grilled Chicken */}
        <rect x="55" y="28" width="18" height="10" rx="4" fill="#b45309" transform="rotate(15 64 33)" />
        <rect x="57" y="38" width="16" height="9" rx="4" fill="#d97706" transform="rotate(-8 65 42)" />
        {/* Sweet Potato & Herbs */}
        <circle cx="48" cy="52" r="5" fill="#ea580c" />
        <circle cx="58" cy="54" r="4.5" fill="#f97316" />
        <circle cx="68" cy="50" r="3" fill="#15803d" />
      </svg>
    </div>
  );
}

function MockGeneratedArtwork({ title, model, ratio }) {
  return (
    <div className="mt-3 rounded-2xl overflow-hidden border border-black/10 dark:border-white/10 shadow-md">
      <div className="relative aspect-[16/9] w-full overflow-hidden">
        <svg viewBox="0 0 640 360" className="w-full h-full block">
          <defs>
            <linearGradient id="artSky" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0f172a" />
              <stop offset="48%" stopColor="#1e3a8a" />
              <stop offset="100%" stopColor="#0891b2" />
            </linearGradient>
            <radialGradient id="artGlow" cx="68%" cy="34%" r="48%">
              <stop offset="0%" stopColor="#67e8f9" stopOpacity="0.65" />
              <stop offset="50%" stopColor="#818cf8" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#0f172a" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="cardGlass" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#ffffff" stopOpacity="0.06" />
            </linearGradient>
          </defs>
          <rect width="640" height="360" fill="url(#artSky)" />
          <rect width="640" height="360" fill="url(#artGlow)" />
          {/* Orbital rings */}
          <ellipse cx="340" cy="190" rx="220" ry="72" fill="none" stroke="#38bdf8" strokeOpacity="0.28" strokeWidth="1.5" transform="rotate(-11 340 190)" />
          <ellipse cx="340" cy="190" rx="150" ry="48" fill="none" stroke="#c084fc" strokeOpacity="0.32" strokeWidth="1.5" transform="rotate(14 340 190)" />
          {/* Floating glass cards */}
          <rect x="108" y="84" width="180" height="114" rx="16" fill="url(#cardGlass)" stroke="#ffffff" strokeOpacity="0.28" />
          <rect x="128" y="106" width="84" height="10" rx="5" fill="#e0f2fe" fillOpacity="0.8" />
          <rect x="128" y="126" width="136" height="8" rx="4" fill="#bae6fd" fillOpacity="0.4" />
          <rect x="128" y="142" width="112" height="8" rx="4" fill="#bae6fd" fillOpacity="0.3" />
          <circle cx="258" cy="112" r="10" fill="#22d3ee" fillOpacity="0.85" />

          <rect x="330" y="128" width="204" height="126" rx="18" fill="url(#cardGlass)" stroke="#ffffff" strokeOpacity="0.35" />
          <rect x="352" y="152" width="110" height="10" rx="5" fill="#ffffff" fillOpacity="0.9" />
          <rect x="352" y="176" width="156" height="46" rx="10" fill="#0f172a" fillOpacity="0.4" />
          <circle cx="384" cy="199" r="9" fill="#34d399" />
          <circle cx="424" cy="199" r="9" fill="#fbbf24" />
          <circle cx="464" cy="199" r="9" fill="#a78bfa" />
          {/* Nodes representing 9 agents */}
          <circle cx="195" cy="245" r="7" fill="#38bdf8" />
          <circle cx="265" cy="272" r="5" fill="#f472b6" />
          <circle cx="495" cy="88" r="8" fill="#67e8f9" />
        </svg>
        <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-[11px] font-medium text-white/95 bg-slate-950/60 backdrop-blur-md px-3 py-1.5 rounded-xl border border-white/15">
          <span className="truncate">{title}</span>
          <span className="font-mono text-[10px] text-cyan-200 shrink-0 ml-2">{model} · {ratio}</span>
        </div>
      </div>
    </div>
  );
}

// ============================================================================
// 3. MAIN PROTOTYPE APPLICATION
// ============================================================================

export default function App() {
  // --- Variant Selection & URL ?variant=1..4 Sync ---
  const [variant, setVariant] = useState(() => {
    try {
      const params = new URLSearchParams(window.location.search);
      const parsed = parseInt(params.get('variant') || '1', 10);
      return [1, 2, 3, 4].includes(parsed) ? parsed : 1;
    } catch {
      return 1;
    }
  });

  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('variant', String(variant));
      window.history.replaceState(null, '', url.toString());
    } catch {
      // Safe fallback in restricted iframe previews
    }
  }, [variant]);

  // --- Shared 9-Agent Hub State (In-Memory Only) ---
  const [activeAgent, setActiveAgent] = useState('weather'); // 'general' | 'weather' | 'email' | 'sheets' | 'food' | 'image' | 'coding'
  const [threadsByAgent, setThreadsByAgent] = useState(INITIAL_THREADS);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [loadingLabel, setLoadingLabel] = useState('Thinking...');

  // Always-available composer toggles (Agents 06, 07, 08)
  const [toggles, setToggles] = useState({
    voiceAutoSpeak: false,
    rag: false,
    webSearch: true,
  });

  // Voice recording simulation (Agent 06)
  const [isRecording, setIsRecording] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState(null);

  // GPS state for Agent 01
  const [gpsEnabled, setGpsEnabled] = useState(true);
  const gpsCoords = { city: 'Cairo, EG', lat: 30.04, lon: 31.23 };

  // Food attachment state for Agent 04
  const [pendingFoodPhoto, setPendingFoodPhoto] = useState(false);

  // Tiered Access Simulator
  const [authMode, setAuthMode] = useState('public'); // 'public' | 'oauth'
  const [freeRemaining, setFreeRemaining] = useState(3);
  const [sandboxUnlocked, setSandboxUnlocked] = useState(false);

  // Right-side Collapsible Workspace Panel (Sheets 03, RAG 07, Code 09)
  const [rightPanelOpen, setRightPanelOpen] = useState(false);
  const [rightPanelTab, setRightPanelTab] = useState('sheets'); // 'sheets' | 'rag' | 'code'

  // Workspace mock data
  const [sheetRows, setSheetRows] = useState(INITIAL_SHEETS_ROWS);
  const [ragDocs, setRagDocs] = useState(INITIAL_RAG_DOCS);
  const [codeTab, setCodeTab] = useState('flask');
  const [copiedCode, setCopiedCode] = useState(false);

  // UI Popovers & Drawers
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [stateInspectorOpen, setStateInspectorOpen] = useState(false);
  const [toastNotice, setToastNotice] = useState(null);

  const chatEndRef = useRef(null);
  const plusMenuRef = useRef(null);

  // Derived active agent metadata
  const currentAgentObj = useMemo(
    () => SPECIALIZED_AGENTS.find((a) => a.id === activeAgent) || null,
    [activeAgent]
  );

  const currentMessages = threadsByAgent[activeAgent] || [];

  const isCurrentAgentGated =
    currentAgentObj?.access === 'gated' && authMode === 'public' && !sandboxUnlocked;

  // Scroll to bottom when thread updates
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [currentMessages.length, isLoading, activeAgent]);

  // Close "+" menu on outside click
  useEffect(() => {
    function handleOutside(e) {
      if (plusMenuRef.current && !plusMenuRef.current.contains(e.target)) {
        setPlusMenuOpen(false);
      }
    }
    if (plusMenuOpen) {
      document.addEventListener('mousedown', handleOutside);
    }
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [plusMenuOpen]);

  // Helper toast
  const triggerToast = (msg) => {
    setToastNotice(msg);
    setTimeout(() => {
      setToastNotice((prev) => (prev === msg ? null : prev));
    }, 2600);
  };

  // Switch specialized agent mode
  const handleSelectAgent = (agentId) => {
    setActiveAgent(agentId);
    setPlusMenuOpen(false);
    setMobileSidebarOpen(false);
    const found = SPECIALIZED_AGENTS.find((a) => a.id === agentId);
    if (found?.autoPanel) {
      setRightPanelTab(found.autoPanel);
      setRightPanelOpen(true);
    }
  };

  // Handle clicking any of the 9 agents in Mission Control rail
  const handleCatalogClick = (item) => {
    if (item.kind === 'agent') {
      handleSelectAgent(item.id);
    } else if (item.id === 'voice') {
      setToggles((t) => ({ ...t, voiceAutoSpeak: !t.voiceAutoSpeak }));
      triggerToast(`Voice Auto-Speak ${!toggles.voiceAutoSpeak ? 'ON' : 'OFF'}`);
    } else if (item.id === 'rag') {
      const next = !toggles.rag;
      setToggles((t) => ({ ...t, rag: next }));
      if (next) {
        setRightPanelTab('rag');
        setRightPanelOpen(true);
      }
    } else if (item.id === 'webSearch') {
      setToggles((t) => ({ ...t, webSearch: !t.webSearch }));
    }
  };

  // Toggle RAG with convenience panel open
  const toggleRag = () => {
    const next = !toggles.rag;
    setToggles((t) => ({ ...t, rag: next }));
    if (next) {
      setRightPanelTab('rag');
    }
  };

  // Simulate 1.5s turn-based voice recording (Agent 06)
  const handleMicClick = () => {
    if (isRecording || isLoading) return;
    setIsRecording(true);
    setTimeout(() => {
      setIsRecording(false);
      const transcript =
        currentAgentObj?.voiceTranscript ||
        'Give me a quick overview of what all 9 agents in this hub can do.';
      setInputText(transcript);
      triggerToast('Voice transcribed via /api/voice/transcribe');
    }, 1500);
  };

  // Attach mock food photo (Agent 04)
  const handleAttachFoodPhoto = () => {
    setActiveAgent('food');
    setPendingFoodPhoto(true);
    setPlusMenuOpen(false);
    if (!inputText.trim()) {
      setInputText('Analyze calories and macros in this grilled chicken bowl.');
    }
    triggerToast('Attached food photo via /api/upload (img_food_04)');
  };

  // Upload mock RAG PDF (Agent 07)
  const handleUploadMockPdf = () => {
    const num = ragDocs.length + 1;
    const newDoc = {
      id: `doc-10${num}`,
      name: `AI_Agent_Spec_v${num}.pdf`,
      pages: 6 + num * 2,
      chunks: 18 + num * 7,
      size: `${(0.7 + num * 0.25).toFixed(1)} MB`,
      active: true,
    };
    setRagDocs((prev) => [...prev, newDoc]);
    setToggles((t) => ({ ...t, rag: true }));
    setRightPanelTab('rag');
    setRightPanelOpen(true);
    setPlusMenuOpen(false);
    triggerToast(`Indexed ${newDoc.name} via /api/rag/upload`);
  };

  // Edit cell in Google Sheets workspace (Agent 03)
  const handleSheetCellChange = (rowId, field, value) => {
    setSheetRows((prev) =>
      prev.map((row) => (row.id === rowId ? { ...row, [field]: value } : row))
    );
  };

  const handleAddSheetRow = () => {
    const nextId = sheetRows.length + 1;
    setSheetRows((prev) => [
      ...prev,
      {
        id: nextId,
        service: `New AI Tool #${nextId}`,
        category: 'Experiment',
        monthly: '$25',
        status: 'Active',
      },
    ]);
  };

  // Copy code artifact (Agent 09)
  const handleCopyCode = () => {
    try {
      navigator.clipboard?.writeText(CODE_ARTIFACTS[codeTab].code);
    } catch {
      // ignore in sandbox
    }
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 1800);
  };

  // Reset current thread
  const handleNewChat = () => {
    setThreadsByAgent((prev) => ({
      ...prev,
      [activeAgent]: [
        {
          id: `fresh-${Date.now()}`,
          role: 'assistant',
          timestamp: 'Just now',
          text: currentAgentObj
            ? `Started a fresh isolated thread for Agent ${currentAgentObj.number} (${currentAgentObj.name}). Previous threads in other agents remain untouched.`
            : 'Started a fresh General Hub thread. Pick any agent from "+" or toggle Voice, RAG, and Web Search below.',
          meta: { badge: 'New Thread · Clean Context' },
        },
      ],
    }));
    setMobileSidebarOpen(false);
  };

  // Build dynamic Flask POST /api/chat payload (surfaced in State Inspector!)
  const activeAttachmentIds = useMemo(() => {
    const ids = [];
    if (toggles.rag) {
      ragDocs.filter((d) => d.active).forEach((d) => ids.push(d.id));
    }
    if (pendingFoodPhoto) {
      ids.push('img_food_04');
    }
    return ids;
  }, [toggles.rag, ragDocs, pendingFoodPhoto]);

  const liveFlaskPayload = useMemo(
    () => ({
      endpoint: 'POST /api/chat',
      headers: {
        'Content-Type': 'application/json',
        credentials: authMode === 'oauth' ? 'include (HttpOnly Google OAuth)' : 'public-ip-rate-limit',
      },
      body: {
        agent_id: activeAgent,
        toggles: {
          rag: toggles.rag,
          webSearch: toggles.webSearch,
          voiceAutoSpeak: toggles.voiceAutoSpeak,
        },
        message: inputText.trim() || '<user message>',
        attachment_ids: activeAttachmentIds,
        location: activeAgent === 'weather' && gpsEnabled ? { lat: gpsCoords.lat, lon: gpsCoords.lon } : null,
        sandbox_mode: authMode === 'public' && sandboxUnlocked,
      },
    }),
    [activeAgent, toggles, inputText, activeAttachmentIds, gpsEnabled, authMode, sandboxUnlocked]
  );

  // Send message (700ms simulated Flask latency + tailored mock response)
  const handleSendMessage = (overrideText) => {
    const text = (typeof overrideText === 'string' ? overrideText : inputText).trim();
    if (!text || isLoading) return;

    if (isCurrentAgentGated) {
      triggerToast('Sign in with Google or enable Demo Sandbox to run gated agents.');
      return;
    }

    if (authMode === 'public' && freeRemaining <= 0) {
      triggerToast('Public rate limit reached (0/5). Switch to Google OAuth or reset quota.');
      return;
    }

    const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const hadFoodPhoto = pendingFoodPhoto;

    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      timestamp: now,
      text,
      meta: hadFoodPhoto ? { attachedFood: 'meal_upload_live.jpg' } : undefined,
    };

    setThreadsByAgent((prev) => ({
      ...prev,
      [activeAgent]: [...(prev[activeAgent] || []), userMsg],
    }));

    setInputText('');
    setPendingFoodPhoto(false);
    setIsLoading(true);

    if (authMode === 'public') {
      setFreeRemaining((c) => Math.max(0, c - 1));
    }

    // Dynamic loading message based on active toggles & agent
    if (toggles.webSearch && toggles.rag) {
      setLoadingLabel('Searching live web & querying RAG docs...');
    } else if (toggles.webSearch) {
      setLoadingLabel('Searching the web & newsletters...');
    } else if (toggles.rag) {
      setLoadingLabel(`Retrieving chunks from ${ragDocs.filter((d) => d.active).length} RAG PDFs...`);
    } else if (activeAgent === 'weather') {
      setLoadingLabel('Fetching GPS forecast...');
    } else if (activeAgent === 'food') {
      setLoadingLabel('Running Gemini Vision nutrition scan...');
    } else if (activeAgent === 'image') {
      setLoadingLabel('Rendering Gemini image concept...');
    } else if (activeAgent === 'coding') {
      setLoadingLabel('Synthesizing code artifact...');
    } else {
      setLoadingLabel('Thinking...');
    }

    const activeAgentSnapshot = activeAgent;
    const togglesSnapshot = { ...toggles };
    const activeDocNames = ragDocs.filter((d) => d.active).map((d) => d.name);

    setTimeout(() => {
      const botId = `a-${Date.now()}`;
      let replyText = '';
      const meta = {};

      if (togglesSnapshot.webSearch) {
        meta.webSources = ['Weather.gov / Open-Meteo', 'AI Weekly Newsletter #142'];
      }
      if (togglesSnapshot.rag && activeDocNames.length > 0) {
        meta.ragSources = activeDocNames.slice(0, 2);
      }
      if (togglesSnapshot.voiceAutoSpeak) {
        meta.voiceReady = true;
      }

      switch (activeAgentSnapshot) {
        case 'weather':
          replyText = gpsEnabled
            ? `Based on GPS (${gpsCoords.lat}, ${gpsCoords.lon} · ${gpsCoords.city}): Clear skies continuing through tonight at 19°C, 0% rain chance, and gentle breeze. Perfect weather for a walk.`
            : `GPS is paused, so I checked Egypt regional conditions: mild 23°C daytime highs with clear evening skies. Enable the GPS chip for hyper-local forecasts.`;
          meta.weatherCard = {
            city: gpsEnabled ? 'Cairo, Egypt' : 'Regional Forecast',
            coords: gpsEnabled ? `${gpsCoords.lat}, ${gpsCoords.lon}` : 'GPS Off',
            temp: gpsEnabled ? '19°C' : '23°C',
            highLow: 'H: 25° / L: 15°',
            condition: 'Clear Evening',
            humidity: '41%',
            wind: '10 km/h NW',
          };
          break;
        case 'email':
          replyText = `Generated an updated spreadsheet digest for "${text}". Ready to dispatch through Flask's authenticated email worker.`;
          meta.emailCard = {
            to: 'team@company-demo.dev',
            subject: 'Automated Spreadsheet Report — Updated KPIs',
            status: authMode === 'oauth' ? 'Queued via Gmail OAuth' : 'Sandbox Preview',
            highlights: [
              'Active agents monitored: 9 / 9 healthy',
              'RAG index hit ratio: 94.2%',
              'Budget variance: -$12.40 under forecast',
            ],
          };
          break;
        case 'sheets':
          replyText = `Synced with "Q4_AI_Hub_Tracker" in the right panel (${sheetRows.length} rows). Total monthly estimate across your tracked services is live—edit any cell directly in the sheet panel.`;
          meta.panelHint = 'sheets';
          break;
        case 'food':
          replyText = hadFoodPhoto
            ? `Scanned your newly uploaded meal photo with Gemini Vision! Estimated ~490 kcal with strong protein density and balanced fiber.`
            : `Based on your meal description, here is the estimated macro profile from Gemini Food Vision. Use "+" → Attach Food Photo for visual plate analysis.`;
          meta.nutritionCard = {
            dish: hadFoodPhoto ? 'Uploaded Meal Plate Scan' : 'Estimated Meal Breakdown',
            confidence: hadFoodPhoto ? '95% Vision Match' : 'Text Estimate',
            calories: 490,
            protein: '39g',
            carbs: '44g',
            fat: '16g',
            note: 'Well-balanced meal with low glycemic spike.',
          };
          break;
        case 'image':
          replyText = `Generated a fresh Gemini Imagen visual tailored to: "${text}". Ready to download for LinkedIn or iterate on framing.`;
          meta.imageCard = {
            title: text.slice(0, 44) + (text.length > 44 ? '…' : ''),
            model: 'gemini-imagen-3',
            ratio: '16:9 · Portfolio HD',
            palette: 'Editorial Gradient',
          };
          break;
        case 'coding':
          replyText = `Updated the code artifact in your Workspace Panel on the right for "${text}". Click "Copy" in the panel header or switch between Flask Python and React TypeScript tabs.`;
          meta.panelHint = 'code';
          break;
        default:
          replyText = `Processed via General Hub Agent for "${text}".${
            togglesSnapshot.webSearch ? ' Enriched with live Web Search context.' : ''
          }${togglesSnapshot.rag ? ` Grounded against ${activeDocNames.length} active RAG document(s).` : ''}`;
          break;
      }

      const botMsg = {
        id: botId,
        role: 'assistant',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        text: replyText,
        meta,
      };

      setThreadsByAgent((prev) => ({
        ...prev,
        [activeAgentSnapshot]: [...(prev[activeAgentSnapshot] || []), botMsg],
      }));
      setIsLoading(false);

      if (togglesSnapshot.voiceAutoSpeak) {
        setSpeakingMsgId(botId);
        setTimeout(() => setSpeakingMsgId((cur) => (cur === botId ? null : cur)), 2400);
      }
    }, 700);
  };

  // ============================================================================
  // 4. VARIANT-SPECIFIC THEME TOKENS (Radically Different Visual Styles)
  // ============================================================================

  const theme = useMemo(() => {
    switch (variant) {
      case 1: // ChatGPT Slate
        return {
          isDark: true,
          rootBg: 'bg-[#212121] text-[#ECECEC] font-sans',
          sidebarBg: 'bg-[#171717] border-r border-white/10',
          headerBg: 'bg-[#212121]/90 backdrop-blur border-b border-white/10',
          composerWrap: 'bg-[#2F2F2F] border border-white/10 rounded-[26px] shadow-xl',
          userBubble: 'bg-[#2F2F2F] text-[#ECECEC] rounded-3xl px-4 py-3',
          botBubble: 'bg-transparent text-[#ECECEC] px-1 py-1',
          cardSurface: 'bg-[#2A2A2A] border border-white/10',
          panelBg: 'bg-[#171717] border-l border-white/10',
          pillActive: 'bg-white text-[#171717]',
          pillIdle: 'bg-white/5 text-neutral-300 hover:bg-white/10 border border-white/10',
          mutedText: 'text-neutral-400',
          headingFont: 'font-semibold tracking-tight',
          sendBtn: 'bg-white text-[#171717] hover:bg-neutral-200',
          accentText: 'text-emerald-400',
        };
      case 2: // Editorial Studio
        return {
          isDark: false,
          rootBg: 'bg-[#FAF9F6] text-[#1C1917] font-sans',
          sidebarBg: 'bg-[#F3F1EC] border-r border-[#E7E5E4]',
          headerBg: 'bg-[#FAF9F6]/90 backdrop-blur border-b border-[#E7E5E4]',
          composerWrap: 'bg-white border border-[#D6D3D1] rounded-2xl shadow-[0_8px_28px_rgba(28,25,23,0.06)]',
          userBubble: 'bg-[#1C1917] text-[#FAF9F6] rounded-2xl px-4 py-3 shadow-sm',
          botBubble: 'bg-white border border-[#E7E5E4] text-[#1C1917] rounded-2xl px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.03)]',
          cardSurface: 'bg-[#FAF9F6] border border-[#E7E5E4]',
          panelBg: 'bg-white border-l border-[#E7E5E4]',
          pillActive: 'bg-[#1C1917] text-white',
          pillIdle: 'bg-[#F5F5F4] text-[#44403C] hover:bg-[#E7E5E4] border border-[#E7E5E4]',
          mutedText: 'text-[#78716C]',
          headingFont: 'font-serif font-semibold tracking-tight',
          sendBtn: 'bg-[#1C1917] text-[#FAF9F6] hover:bg-[#292524]',
          accentText: 'text-emerald-700',
        };
      case 3: // AI Mission Control
        return {
          isDark: true,
          rootBg: 'bg-[#0B1120] text-slate-100 font-sans',
          sidebarBg: 'bg-[#080D1A] border-r border-slate-800',
          headerBg: 'bg-[#0F172A]/95 border-b border-slate-800',
          composerWrap: 'bg-[#0F172A] border border-cyan-500/30 rounded-xl shadow-[0_0_24px_rgba(34,211,238,0.08)]',
          userBubble: 'bg-indigo-950/70 border border-indigo-500/40 text-indigo-50 rounded-xl px-4 py-3',
          botBubble: 'bg-[#0F172A] border border-slate-800 text-slate-100 rounded-xl px-4 py-3.5',
          cardSurface: 'bg-[#080D1A] border border-slate-700/80',
          panelBg: 'bg-[#080D1A] border-l border-slate-800',
          pillActive: 'bg-cyan-400 text-slate-950 font-semibold',
          pillIdle: 'bg-slate-900 text-slate-300 hover:bg-slate-800 border border-slate-700',
          mutedText: 'text-slate-400',
          headingFont: 'font-mono font-semibold tracking-tight',
          sendBtn: 'bg-cyan-400 text-slate-950 hover:bg-cyan-300',
          accentText: 'text-cyan-400',
        };
      case 4: // Floating Glass Dock
      default:
        return {
          isDark: false,
          rootBg: 'bg-gradient-to-br from-sky-50 via-indigo-50/70 to-emerald-50/70 text-slate-800 font-sans',
          sidebarBg: 'bg-white/65 backdrop-blur-xl border border-white/80 shadow-[0_8px_30px_rgba(15,23,42,0.06)]',
          headerBg: 'bg-white/55 backdrop-blur-xl border border-white/80 shadow-sm',
          composerWrap: 'bg-white/80 backdrop-blur-2xl border border-white shadow-[0_12px_40px_rgba(30,58,138,0.1)] rounded-[28px]',
          userBubble: 'bg-gradient-to-br from-indigo-600 to-sky-600 text-white rounded-3xl px-4 py-3 shadow-md shadow-indigo-500/15',
          botBubble: 'bg-white/75 backdrop-blur-xl border border-white/90 text-slate-800 rounded-3xl px-5 py-4 shadow-[0_4px_20px_rgba(15,23,42,0.04)]',
          cardSurface: 'bg-white/85 border border-slate-200/70',
          panelBg: 'bg-white/75 backdrop-blur-2xl border border-white/90 shadow-[0_12px_40px_rgba(15,23,42,0.08)]',
          pillActive: 'bg-indigo-600 text-white shadow-sm',
          pillIdle: 'bg-white/70 text-slate-700 hover:bg-white border border-slate-200/80',
          mutedText: 'text-slate-500',
          headingFont: 'font-semibold tracking-tight',
          sendBtn: 'bg-gradient-to-r from-indigo-600 to-sky-500 text-white hover:opacity-95 shadow-md shadow-indigo-500/20',
          accentText: 'text-indigo-600',
        };
    }
  }, [variant]);

  // ============================================================================
  // 5. SUB-COMPONENTS (Reusable Inside Single File)
  // ============================================================================

  // Tiered Access Banner (shown cleanly inside gated agents when in Public Visitor mode)
  const renderGatingBanner = () => {
    if (!isCurrentAgentGated) return null;
    return (
      <div
        className={`mb-4 rounded-2xl p-4 border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
          variant === 3
            ? 'bg-amber-950/35 border-amber-500/40 text-amber-100'
            : theme.isDark
            ? 'bg-amber-500/10 border-amber-500/30 text-amber-100'
            : 'bg-amber-50/90 border-amber-200 text-amber-950'
        }`}
      >
        <div className="flex items-start gap-3">
          <div
            className={`p-2 rounded-xl shrink-0 ${
              theme.isDark ? 'bg-amber-500/20 text-amber-300' : 'bg-amber-100 text-amber-700'
            }`}
          >
            <Lock className="w-4 h-4" />
          </div>
          <div>
            <p className={`text-sm font-semibold ${variant === 2 ? 'font-serif' : ''}`}>
              Agent {currentAgentObj.number} ({currentAgentObj.name}) is Gated for Public Visitors
            </p>
            <p className={`text-xs mt-0.5 ${theme.isDark ? 'text-amber-200/80' : 'text-amber-800/80'}`}>
              Protects private Google Sheets OAuth, email dispatch, and Gemini image credits. Sign in or unlock the safe Demo Sandbox to test live.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={() => {
              setSandboxUnlocked(true);
              triggerToast('Demo Sandbox unlocked for gated agents');
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-medium transition cursor-pointer ${
              theme.isDark
                ? 'bg-white/10 hover:bg-white/15 text-white border border-white/15'
                : 'bg-white hover:bg-amber-100/70 text-amber-900 border border-amber-300'
            }`}
          >
            Try Demo Sandbox
          </button>
          <button
            onClick={() => {
              setAuthMode('oauth');
              triggerToast('Signed in via Google OAuth (HttpOnly session)');
            }}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer ${
              variant === 3
                ? 'bg-cyan-400 text-slate-950 hover:bg-cyan-300'
                : variant === 4
                ? 'bg-indigo-600 text-white hover:bg-indigo-700'
                : theme.isDark
                ? 'bg-white text-neutral-900 hover:bg-neutral-200'
                : 'bg-[#1C1917] text-white hover:bg-stone-800'
            }`}
          >
            Sign in with Google
          </button>
        </div>
      </div>
    );
  };

  // Rich inline message attachments/cards
  const renderMessageCards = (msg) => {
    if (!msg.meta) return null;
    return (
      <div className="mt-2.5 space-y-2.5">
        {/* Attached Food Photo preview on user message */}
        {msg.meta.attachedFood && (
          <div className="flex items-center gap-2.5 p-2 rounded-xl bg-black/15">
            <MockFoodPhotoThumb />
            <div className="text-xs">
              <p className="font-medium">{msg.meta.attachedFood}</p>
              <p className="opacity-75 text-[11px]">Uploaded via /api/upload</p>
            </div>
          </div>
        )}

        {/* Weather GPS Card (Agent 01) */}
        {msg.meta.weatherCard && (
          <div className={`rounded-xl p-3.5 ${theme.cardSurface} flex flex-wrap items-center justify-between gap-3`}>
            <div className="flex items-center gap-3">
              <div className={`p-2.5 rounded-xl ${theme.isDark ? 'bg-sky-500/15 text-sky-400' : 'bg-sky-100 text-sky-700'}`}>
                <CloudSun className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-sm">{msg.meta.weatherCard.city}</span>
                  <span className={`text-[11px] font-mono ${theme.mutedText}`}>{msg.meta.weatherCard.coords}</span>
                </div>
                <p className={`text-xs ${theme.mutedText}`}>
                  {msg.meta.weatherCard.condition} · Humidity {msg.meta.weatherCard.humidity} · Wind {msg.meta.weatherCard.wind}
                </p>
              </div>
            </div>
            <div className="text-right">
              <div className="text-xl font-bold leading-none">{msg.meta.weatherCard.temp}</div>
              <div className={`text-[11px] mt-1 ${theme.mutedText}`}>{msg.meta.weatherCard.highLow}</div>
            </div>
          </div>
        )}

        {/* Email Report Card (Agent 02) */}
        {msg.meta.emailCard && (
          <div className={`rounded-xl p-3.5 ${theme.cardSurface} space-y-2`}>
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-semibold flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-amber-500" />
                {msg.meta.emailCard.subject}
              </span>
              <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${theme.isDark ? 'bg-amber-500/15 text-amber-300' : 'bg-amber-100 text-amber-800'}`}>
                {msg.meta.emailCard.status}
              </span>
            </div>
            <p className={`text-[11px] font-mono ${theme.mutedText}`}>To: {msg.meta.emailCard.to}</p>
            <ul className="space-y-1 pt-1">
              {msg.meta.emailCard.highlights.map((h, idx) => (
                <li key={idx} className="text-xs flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                  <span>{h}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Nutrition Breakdown Card (Agent 04) */}
        {msg.meta.nutritionCard && (
          <div className={`rounded-xl p-3.5 ${theme.cardSurface} space-y-3`}>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <MockFoodPhotoThumb />
                <div>
                  <p className="text-sm font-semibold">{msg.meta.nutritionCard.dish}</p>
                  <span className={`text-[11px] ${theme.accentText}`}>{msg.meta.nutritionCard.confidence}</span>
                </div>
              </div>
              <div className="text-right">
                <span className="text-lg font-bold">{msg.meta.nutritionCard.calories}</span>
                <span className={`block text-[10px] uppercase tracking-wider ${theme.mutedText}`}>kcal</span>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center">
              {[
                { label: 'Protein', val: msg.meta.nutritionCard.protein, color: 'text-emerald-500' },
                { label: 'Carbs', val: msg.meta.nutritionCard.carbs, color: 'text-amber-500' },
                { label: 'Fats', val: msg.meta.nutritionCard.fat, color: 'text-sky-500' },
              ].map((m) => (
                <div
                  key={m.label}
                  className={`rounded-lg py-1.5 px-2 ${theme.isDark ? 'bg-white/5' : 'bg-black/[0.03]'}`}
                >
                  <div className={`text-sm font-bold ${m.color}`}>{m.val}</div>
                  <div className={`text-[10px] ${theme.mutedText}`}>{m.label}</div>
                </div>
              ))}
            </div>
            <p className={`text-xs ${theme.mutedText}`}>{msg.meta.nutritionCard.note}</p>
          </div>
        )}

        {/* Gemini Generated Image Card (Agent 05) */}
        {msg.meta.imageCard && (
          <MockGeneratedArtwork
            title={msg.meta.imageCard.title}
            model={msg.meta.imageCard.model}
            ratio={msg.meta.imageCard.ratio}
          />
        )}

        {/* Open Workspace Panel CTA (Sheets 03 / Code 09) */}
        {msg.meta.panelHint && (
          <button
            onClick={() => {
              setRightPanelTab(msg.meta.panelHint);
              setRightPanelOpen(true);
            }}
            className={`inline-flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-xl transition cursor-pointer ${theme.pillIdle}`}
          >
            {msg.meta.panelHint === 'sheets' ? <Table className="w-3.5 h-3.5 text-emerald-500" /> : <Code2 className="w-3.5 h-3.5 text-cyan-500" />}
            <span>
              {msg.meta.panelHint === 'sheets' ? 'Open Google Sheet in Workspace Panel' : 'Inspect Code Artifact in Workspace Panel'}
            </span>
            <PanelRight className="w-3.5 h-3.5 opacity-70" />
          </button>
        )}

        {/* Capability Citations (Web Search 08, RAG 07, Voice Playback 06) */}
        {(msg.meta.webSources || msg.meta.ragSources || msg.meta.voiceReady) && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            {msg.meta.webSources?.map((src) => (
              <span
                key={src}
                className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full ${
                  theme.isDark ? 'bg-sky-500/15 text-sky-300' : 'bg-sky-50 text-sky-700 border border-sky-200'
                }`}
              >
                <Globe className="w-2.5 h-2.5" /> {src}
              </span>
            ))}
            {msg.meta.ragSources?.map((doc) => (
              <button
                key={doc}
                onClick={() => {
                  setRightPanelTab('rag');
                  setRightPanelOpen(true);
                }}
                className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full cursor-pointer ${
                  theme.isDark ? 'bg-emerald-500/15 text-emerald-300' : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                }`}
              >
                <FileText className="w-2.5 h-2.5" /> {doc}
              </button>
            ))}
            {msg.meta.voiceReady && (
              <button
                onClick={() => {
                  setSpeakingMsgId(speakingMsgId === msg.id ? null : msg.id);
                }}
                className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full cursor-pointer ${
                  speakingMsgId === msg.id
                    ? 'bg-rose-500 text-white animate-pulse'
                    : theme.isDark
                    ? 'bg-violet-500/15 text-violet-300'
                    : 'bg-violet-50 text-violet-700 border border-violet-200'
                }`}
              >
                <Volume2 className="w-2.5 h-2.5" />
                {speakingMsgId === msg.id ? 'Playing Voice Reply...' : 'Play Spoken Reply'}
              </button>
            )}
          </div>
        )}
      </div>
    );
  };

  // ============================================================================
  // 6. COLLAPSIBLE RIGHT-SIDE WORKSPACE PANEL (Sheets 03 / RAG 07 / Code 09)
  // ============================================================================

  const renderRightPanel = () => {
    if (!rightPanelOpen) return null;

    const panelContainerClass =
      variant === 4
        ? `fixed xl:static inset-y-4 right-4 xl:inset-auto z-30 w-[92vw] sm:w-[400px] xl:w-[390px] xl:my-3 xl:mr-3 rounded-3xl flex flex-col overflow-hidden ${theme.panelBg}`
        : `fixed xl:static inset-y-0 right-0 z-30 w-[92vw] sm:w-[400px] xl:w-[390px] flex flex-col overflow-hidden ${theme.panelBg}`;

    return (
      <aside className={panelContainerClass}>
        {/* Panel Header */}
        <div
          className={`px-4 py-3 flex items-center justify-between border-b ${
            theme.isDark ? 'border-white/10' : 'border-black/10'
          }`}
        >
          <div className="flex items-center gap-1.5">
            {[
              { id: 'sheets', label: '03 Sheets', icon: Table },
              { id: 'rag', label: '07 RAG Docs', icon: FileText },
              { id: 'code', label: '09 Code', icon: Code2 },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = rightPanelTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setRightPanelTab(tab.id)}
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
                    active ? theme.pillActive : theme.pillIdle
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
          <button
            onClick={() => setRightPanelOpen(false)}
            title="Close workspace panel"
            className={`p-1.5 rounded-lg transition cursor-pointer ${theme.pillIdle}`}
          >
            <PanelRightClose className="w-4 h-4" />
          </button>
        </div>

        {/* Panel Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {/* TAB 1: GOOGLE SHEETS (Agent 03) */}
          {rightPanelTab === 'sheets' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className={`text-sm ${theme.headingFont}`}>Q4_AI_Hub_Tracker</h3>
                  <p className={`text-[11px] ${theme.mutedText}`}>
                    Click any cell to edit in memory · Agent 03
                  </p>
                </div>
                <button
                  onClick={handleAddSheetRow}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 cursor-pointer ${theme.pillActive}`}
                >
                  <Plus className="w-3.5 h-3.5" /> Row
                </button>
              </div>

              <div className={`rounded-xl overflow-hidden border ${theme.isDark ? 'border-white/10' : 'border-stone-200'}`}>
                <table className="w-full text-xs text-left">
                  <thead className={theme.isDark ? 'bg-white/5 text-neutral-300' : 'bg-stone-100 text-stone-600'}>
                    <tr>
                      <th className="px-2.5 py-2 font-medium">Service</th>
                      <th className="px-2.5 py-2 font-medium">Cost</th>
                      <th className="px-2.5 py-2 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className={`divide-y ${theme.isDark ? 'divide-white/10' : 'divide-stone-200'}`}>
                    {sheetRows.map((row) => (
                      <tr key={row.id}>
                        <td className="p-1.5">
                          <input
                            value={row.service}
                            onChange={(e) => handleSheetCellChange(row.id, 'service', e.target.value)}
                            className={`w-full bg-transparent px-1.5 py-1 rounded text-xs focus:outline-none focus:ring-1 ${
                              theme.isDark ? 'focus:ring-cyan-400' : 'focus:ring-indigo-500'
                            }`}
                          />
                        </td>
                        <td className="p-1.5 w-20">
                          <input
                            value={row.monthly}
                            onChange={(e) => handleSheetCellChange(row.id, 'monthly', e.target.value)}
                            className={`w-full bg-transparent px-1.5 py-1 rounded text-xs font-mono focus:outline-none focus:ring-1 ${
                              theme.isDark ? 'focus:ring-cyan-400' : 'focus:ring-indigo-500'
                            }`}
                          />
                        </td>
                        <td className="p-1.5 w-20">
                          <span
                            className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-medium ${
                              row.status === 'Active'
                                ? theme.isDark
                                  ? 'bg-emerald-500/15 text-emerald-300'
                                  : 'bg-emerald-100 text-emerald-700'
                                : theme.isDark
                                ? 'bg-amber-500/15 text-amber-300'
                                : 'bg-amber-100 text-amber-700'
                            }`}
                          >
                            {row.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className={`p-3 rounded-xl text-xs ${theme.cardSurface} flex items-center justify-between`}>
                <span className={theme.mutedText}>OAuth Sync Mode</span>
                <span className="font-mono font-medium">
                  {authMode === 'oauth' ? 'Private Google Drive' : sandboxUnlocked ? 'Demo Sandbox Sheet' : 'Locked (Public)'}
                </span>
              </div>
            </div>
          )}

          {/* TAB 2: RAG DOCUMENTS (Agent 07) */}
          {rightPanelTab === 'rag' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className={`text-sm ${theme.headingFont}`}>RAG Knowledge Base</h3>
                  <p className={`text-[11px] ${theme.mutedText}`}>
                    Uploaded once via /api/rag/upload · Toggle per file
                  </p>
                </div>
                <button
                  onClick={handleUploadMockPdf}
                  className={`px-2.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 cursor-pointer ${theme.pillActive}`}
                >
                  <Upload className="w-3.5 h-3.5" /> Add PDF
                </button>
              </div>

              <div className="space-y-2">
                {ragDocs.map((doc) => (
                  <div
                    key={doc.id}
                    className={`p-3 rounded-xl ${theme.cardSurface} flex items-center justify-between gap-2`}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className={`p-2 rounded-lg shrink-0 ${theme.isDark ? 'bg-emerald-500/15 text-emerald-400' : 'bg-emerald-100 text-emerald-700'}`}>
                        <FileText className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-xs font-medium truncate">{doc.name}</p>
                        <p className={`text-[11px] ${theme.mutedText}`}>
                          {doc.pages} pgs · {doc.chunks} chunks · {doc.size}
                        </p>
                      </div>
                    </div>
                    <button
                      onClick={() =>
                        setRagDocs((prev) =>
                          prev.map((d) => (d.id === doc.id ? { ...d, active: !d.active } : d))
                        )
                      }
                      className={`px-2.5 py-1 rounded-full text-[10px] font-semibold transition cursor-pointer shrink-0 ${
                        doc.active
                          ? 'bg-emerald-500 text-white'
                          : theme.isDark
                          ? 'bg-white/10 text-neutral-400'
                          : 'bg-stone-200 text-stone-600'
                      }`}
                    >
                      {doc.active ? 'Active' : 'Muted'}
                    </button>
                  </div>
                ))}
              </div>

              <div className={`p-3 rounded-xl text-xs ${theme.cardSurface} flex items-center justify-between`}>
                <span className={theme.mutedText}>RAG Grounding Toggle</span>
                <button
                  onClick={() => setToggles((t) => ({ ...t, rag: !t.rag }))}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer ${
                    toggles.rag ? 'bg-emerald-500 text-white' : theme.pillIdle
                  }`}
                >
                  {toggles.rag ? 'ON in /api/chat' : 'OFF (Click to enable)'}
                </button>
              </div>
            </div>
          )}

          {/* TAB 3: CODE ARTIFACT (Agent 09) */}
          {rightPanelTab === 'code' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setCodeTab('flask')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-mono cursor-pointer ${
                      codeTab === 'flask' ? theme.pillActive : theme.pillIdle
                    }`}
                  >
                    routes.py
                  </button>
                  <button
                    onClick={() => setCodeTab('react')}
                    className={`px-2.5 py-1 rounded-lg text-xs font-mono cursor-pointer ${
                      codeTab === 'react' ? theme.pillActive : theme.pillIdle
                    }`}
                  >
                    sendChat.ts
                  </button>
                </div>
                <button
                  onClick={handleCopyCode}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 cursor-pointer ${theme.pillIdle}`}
                >
                  {copiedCode ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedCode ? 'Copied' : 'Copy'}</span>
                </button>
              </div>

              <div className="rounded-xl overflow-hidden border border-slate-700/80 bg-[#0B1120] text-slate-100">
                <div className="px-3 py-2 bg-slate-900/90 border-b border-slate-800 flex items-center justify-between text-[11px] font-mono text-slate-400">
                  <span>{CODE_ARTIFACTS[codeTab].filename}</span>
                  <span className="text-cyan-400">{CODE_ARTIFACTS[codeTab].language}</span>
                </div>
                <pre className="p-3.5 text-[11px] leading-relaxed font-mono overflow-x-auto text-sky-100">
                  <code>{CODE_ARTIFACTS[codeTab].code}</code>
                </pre>
              </div>
            </div>
          )}
        </div>
      </aside>
    );
  };

  // ============================================================================
  // 7. LEFT SIDEBAR (Distinct Layout per Variant!)
  // ============================================================================

  const renderSidebar = () => {
    // Variant 4: Floating Glass Slim Icon Rail (desktop) + Expandable Mobile Drawer
    if (variant === 4) {
      return (
        <>
          {/* Desktop Slim Floating Rail */}
          <nav
            className={`hidden lg:flex flex-col items-center justify-between w-16 my-3 ml-3 py-3 rounded-3xl shrink-0 ${theme.sidebarBg}`}
          >
            <div className="flex flex-col items-center gap-2">
              <button
                onClick={handleNewChat}
                title="New Chat in Current Agent"
                className="w-10 h-10 rounded-2xl bg-gradient-to-br from-indigo-600 to-sky-500 text-white flex items-center justify-center shadow-md hover:scale-105 transition cursor-pointer"
              >
                <Sparkles className="w-5 h-5" />
              </button>
              <div className="w-7 h-px bg-slate-200/80 my-1" />
              {SPECIALIZED_AGENTS.map((agent) => {
                const Icon = agent.icon;
                const active = activeAgent === agent.id;
                return (
                  <button
                    key={agent.id}
                    onClick={() => handleSelectAgent(agent.id)}
                    title={`${agent.number} · ${agent.name} (${agent.access === 'gated' ? 'Gated' : 'Public'})`}
                    className={`relative w-10 h-10 rounded-2xl flex items-center justify-center transition cursor-pointer ${
                      active
                        ? 'bg-indigo-600 text-white shadow-md shadow-indigo-500/25'
                        : 'text-slate-600 hover:bg-white/90'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {agent.access === 'gated' && authMode === 'public' && !sandboxUnlocked && (
                      <span className="absolute -top-0.5 -right-0.5 w-2.5 h-2.5 rounded-full bg-amber-400 border-2 border-white" />
                    )}
                  </button>
                );
              })}
            </div>

            <div className="flex flex-col items-center gap-2">
              <button
                onClick={() => {
                  setRightPanelTab('rag');
                  setRightPanelOpen((o) => !o);
                }}
                title="Toggle Workspace Panel (Sheets / RAG / Code)"
                className={`w-10 h-10 rounded-2xl flex items-center justify-center transition cursor-pointer ${
                  rightPanelOpen ? 'bg-slate-800 text-white' : 'text-slate-600 hover:bg-white/90'
                }`}
              >
                <Layers className="w-4 h-4" />
              </button>
            </div>
          </nav>

          {/* Mobile Drawer for Variant 4 */}
          {mobileSidebarOpen && (
            <div className="fixed inset-0 z-40 lg:hidden flex">
              <div className="w-72 max-w-[82vw] m-3 rounded-3xl p-4 flex flex-col bg-white/95 backdrop-blur-2xl shadow-2xl border border-white">
                <div className="flex items-center justify-between mb-4">
                  <span className="font-semibold text-sm">9-Agent Glass Hub</span>
                  <button onClick={() => setMobileSidebarOpen(false)} className="p-1.5 rounded-lg bg-slate-100">
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="space-y-1.5 flex-1 overflow-y-auto">
                  {SPECIALIZED_AGENTS.map((agent) => {
                    const Icon = agent.icon;
                    return (
                      <button
                        key={agent.id}
                        onClick={() => handleSelectAgent(agent.id)}
                        className={`w-full flex items-center justify-between px-3 py-2.5 rounded-2xl text-xs font-medium cursor-pointer ${
                          activeAgent === agent.id ? 'bg-indigo-600 text-white' : 'hover:bg-slate-100 text-slate-700'
                        }`}
                      >
                        <span className="flex items-center gap-2.5">
                          <Icon className="w-4 h-4" />
                          {agent.number} {agent.name}
                        </span>
                        <span className="opacity-70">{(threadsByAgent[agent.id] || []).length}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="flex-1 bg-slate-900/25 backdrop-blur-xs" onClick={() => setMobileSidebarOpen(false)} />
            </div>
          )}
        </>
      );
    }

    // Variant 3: High-Density AI Mission Control 9-Agent Rail (shows 01..09 explicitly!)
    if (variant === 3) {
      const content = (
        <div className="flex flex-col h-full">
          <div className="p-3.5 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-cyan-500/15 border border-cyan-400/40 flex items-center justify-center text-cyan-400">
                <Cpu className="w-4 h-4" />
              </div>
              <div>
                <div className="text-xs font-mono font-bold text-slate-100">AGENT_HUB // v1</div>
                <div className="text-[10px] font-mono text-cyan-400">9 MODULES ONLINE</div>
              </div>
            </div>
            <button
              onClick={handleNewChat}
              title="Reset active agent context"
              className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 text-slate-300 hover:text-cyan-300 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
            <div className="px-2 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-500">
              All 9 Agents & Capabilities
            </div>
            {ALL_NINE_CATALOG.map((item) => {
              const Icon = item.icon;
              const isSelected =
                item.kind === 'agent'
                  ? activeAgent === item.id
                  : item.id === 'voice'
                  ? toggles.voiceAutoSpeak
                  : item.id === 'rag'
                  ? toggles.rag
                  : toggles.webSearch;
              const isGated = item.access === 'gated' && authMode === 'public' && !sandboxUnlocked;

              return (
                <button
                  key={item.number}
                  onClick={() => handleCatalogClick(item)}
                  className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-xs transition cursor-pointer border ${
                    isSelected
                      ? 'bg-cyan-500/15 border-cyan-400/50 text-cyan-200 shadow-[0_0_12px_rgba(34,211,238,0.12)]'
                      : 'bg-transparent border-transparent text-slate-300 hover:bg-slate-900 hover:border-slate-800'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono text-[10px] text-slate-500">{item.number}</span>
                    <Icon className={`w-3.5 h-3.5 shrink-0 ${isSelected ? 'text-cyan-400' : 'text-slate-400'}`} />
                    <span className="truncate font-medium">{item.name}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {item.kind === 'toggle' ? (
                      <span
                        className={`text-[9px] font-mono px-1.5 py-0.5 rounded ${
                          isSelected ? 'bg-cyan-400 text-slate-950 font-bold' : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {isSelected ? 'ON' : 'OFF'}
                      </span>
                    ) : isGated ? (
                      <Lock className="w-3 h-3 text-amber-400" />
                    ) : (
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          isSelected ? 'bg-cyan-400 animate-pulse' : 'bg-emerald-500/70'
                        }`}
                      />
                    )}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="p-3 border-t border-slate-800 text-[10px] font-mono text-slate-400 space-y-1">
            <div className="flex justify-between">
              <span>BACKEND</span>
              <span className="text-emerald-400">FLASK :5000</span>
            </div>
            <div className="flex justify-between">
              <span>THREADS</span>
              <span className="text-slate-200">{Object.keys(threadsByAgent).length} ISOLATED</span>
            </div>
          </div>
        </div>
      );

      return (
        <>
          <aside className={`hidden lg:block w-64 shrink-0 ${theme.sidebarBg}`}>{content}</aside>
          {mobileSidebarOpen && (
            <div className="fixed inset-0 z-40 lg:hidden flex">
              <div className={`w-64 max-w-[82vw] ${theme.sidebarBg}`}>{content}</div>
              <div className="flex-1 bg-black/60" onClick={() => setMobileSidebarOpen(false)} />
            </div>
          )}
        </>
      );
    }

    // Variant 1 (ChatGPT Slate) & Variant 2 (Editorial Studio) Left Sidebar
    const standardSidebar = (
      <div className="flex flex-col h-full p-3">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2 px-1">
            <div
              className={`w-7 h-7 rounded-lg flex items-center justify-center ${
                variant === 2 ? 'bg-[#1C1917] text-[#FAF9F6]' : 'bg-white text-[#171717]'
              }`}
            >
              <Sparkles className="w-4 h-4" />
            </div>
            <span className={`text-sm ${theme.headingFont}`}>
              {variant === 2 ? 'AI Studio' : '9-Agent Hub'}
            </span>
          </div>
          <button
            onClick={handleNewChat}
            title="New Chat"
            className={`px-2.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1 transition cursor-pointer ${theme.pillIdle}`}
          >
            <Plus className="w-3.5 h-3.5" /> New
          </button>
        </div>

        {/* Agent Quick-Launch List */}
        <div className="flex-1 overflow-y-auto space-y-4">
          <div>
            <p className={`px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider ${theme.mutedText}`}>
              Specialized Agents
            </p>
            <div className="space-y-0.5">
              {SPECIALIZED_AGENTS.map((agent) => {
                const Icon = agent.icon;
                const active = activeAgent === agent.id;
                const locked = agent.access === 'gated' && authMode === 'public' && !sandboxUnlocked;
                const count = (threadsByAgent[agent.id] || []).length;

                return (
                  <button
                    key={agent.id}
                    onClick={() => handleSelectAgent(agent.id)}
                    className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-xs transition cursor-pointer ${
                      active
                        ? variant === 2
                          ? 'bg-white text-[#1C1917] font-semibold shadow-xs border border-[#E7E5E4]'
                          : 'bg-[#2F2F2F] text-white font-medium'
                        : variant === 2
                        ? 'text-[#44403C] hover:bg-[#E7E5E4]/60'
                        : 'text-neutral-300 hover:bg-white/5'
                    }`}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon className="w-4 h-4 shrink-0 opacity-85" />
                      <span className="truncate">
                        {agent.number} · {agent.name}
                      </span>
                    </span>
                    <span className="flex items-center gap-1.5 shrink-0">
                      {locked && <Lock className="w-3 h-3 text-amber-500" />}
                      <span className={`text-[10px] ${theme.mutedText}`}>{count}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Always-on capabilities shortcut */}
          <div>
            <p className={`px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider ${theme.mutedText}`}>
              Always-On Capabilities
            </p>
            <div className="space-y-1 px-1">
              <div className={`flex items-center justify-between px-2 py-1.5 rounded-lg text-xs ${theme.mutedText}`}>
                <span className="flex items-center gap-2">
                  <Mic className="w-3.5 h-3.5" /> 06 · AI Voice
                </span>
                <span className="text-[10px] font-medium">In Composer</span>
              </div>
              <button
                onClick={() => {
                  setRightPanelTab('rag');
                  setRightPanelOpen(true);
                  setMobileSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-2 py-1.5 rounded-lg text-xs cursor-pointer ${
                  theme.isDark ? 'hover:bg-white/5 text-neutral-300' : 'hover:bg-stone-200/60 text-stone-700'
                }`}
              >
                <span className="flex items-center gap-2">
                  <FileText className="w-3.5 h-3.5" /> 07 · RAG Docs ({ragDocs.length})
                </span>
                <span className={`text-[10px] font-semibold ${toggles.rag ? 'text-emerald-500' : theme.mutedText}`}>
                  {toggles.rag ? 'ON' : 'OFF'}
                </span>
              </button>
              <button
                onClick={() => setToggles((t) => ({ ...t, webSearch: !t.webSearch }))}
                className={`w-full flex items-center justify-between px-2 py-1.5 rounded-lg text-xs cursor-pointer ${
                  theme.isDark ? 'hover:bg-white/5 text-neutral-300' : 'hover:bg-stone-200/60 text-stone-700'
                }`}
              >
                <span className="flex items-center gap-2">
                  <Globe className="w-3.5 h-3.5" /> 08 · Web Search
                </span>
                <span className={`text-[10px] font-semibold ${toggles.webSearch ? 'text-sky-500' : theme.mutedText}`}>
                  {toggles.webSearch ? 'ON' : 'OFF'}
                </span>
              </button>
            </div>
          </div>
        </div>

        {/* Footer Visitor Card */}
        <div className={`mt-2 pt-3 border-t ${theme.isDark ? 'border-white/10' : 'border-stone-200'}`}>
          <div className="flex items-center justify-between text-xs px-1">
            <span className="flex items-center gap-2 font-medium truncate">
              <User className="w-3.5 h-3.5 opacity-70" />
              {authMode === 'oauth' ? 'Google OAuth User' : 'LinkedIn Visitor'}
            </span>
            <span className={`text-[10px] ${theme.mutedText}`}>
              {authMode === 'oauth' ? 'Unlimited' : `${freeRemaining}/5 free`}
            </span>
          </div>
        </div>
      </div>
    );

    return (
      <>
        <aside className={`hidden lg:block w-64 shrink-0 ${theme.sidebarBg}`}>{standardSidebar}</aside>
        {mobileSidebarOpen && (
          <div className="fixed inset-0 z-40 lg:hidden flex">
            <div className={`w-64 max-w-[82vw] ${theme.sidebarBg}`}>{standardSidebar}</div>
            <div className="flex-1 bg-black/45" onClick={() => setMobileSidebarOpen(false)} />
          </div>
        )}
      </>
    );
  };

  // ============================================================================
  // 8. COMPOSER BAR WITH "+" MENU, REMOVABLE PILL, TOGGLES & MIC
  // ============================================================================

  const renderComposer = () => {
    const ActiveIcon = currentAgentObj?.icon || Sparkles;

    return (
      <div className={`w-full mx-auto ${variant === 3 ? 'max-w-4xl' : 'max-w-3xl'} px-3 sm:px-5 pb-3 pt-1`}>
        {/* Sample quick-prompt chips for active agent */}
        {currentAgentObj && (
          <div className="flex items-center gap-1.5 overflow-x-auto pb-2 no-scrollbar">
            {currentAgentObj.samplePrompts.map((prompt) => (
              <button
                key={prompt}
                onClick={() => handleSendMessage(prompt)}
                className={`shrink-0 text-[11px] px-2.5 py-1 rounded-full transition cursor-pointer ${theme.pillIdle}`}
              >
                {prompt}
              </button>
            ))}
          </div>
        )}

        {/* Composer Shell */}
        <div className={`relative p-2.5 sm:p-3 transition-all ${theme.composerWrap}`}>
          {/* "+" Agent & Attachment Popover Menu */}
          {plusMenuOpen && (
            <div
              ref={plusMenuRef}
              className={`absolute bottom-full left-0 mb-2.5 z-30 rounded-2xl p-3 shadow-2xl border ${
                variant === 4
                  ? 'w-[min(92vw,440px)] bg-white/95 backdrop-blur-2xl border-white text-slate-800'
                  : theme.isDark
                  ? 'w-[min(92vw,340px)] bg-[#1F1F1F] border-white/15 text-neutral-100'
                  : 'w-[min(92vw,340px)] bg-white border-stone-200 text-stone-900'
              }`}
            >
              <div className="flex items-center justify-between px-1 pb-2 mb-2 border-b border-current/10">
                <span className="text-[11px] font-semibold uppercase tracking-wider opacity-70">
                  Switch Agent Mode or Attach
                </span>
                <button
                  onClick={() => setPlusMenuOpen(false)}
                  className="p-1 rounded-md opacity-60 hover:opacity-100 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>

              {/* Variant 4 uses an oversized visual grid popover; others use a crisp list */}
              <div className={variant === 4 ? 'grid grid-cols-2 gap-2' : 'space-y-1'}>
                {SPECIALIZED_AGENTS.map((agent) => {
                  const Icon = agent.icon;
                  const active = activeAgent === agent.id;
                  const locked = agent.access === 'gated' && authMode === 'public' && !sandboxUnlocked;

                  return (
                    <button
                      key={agent.id}
                      onClick={() => handleSelectAgent(agent.id)}
                      className={`w-full text-left flex items-start gap-2.5 p-2 rounded-xl transition cursor-pointer ${
                        active
                          ? variant === 4
                            ? 'bg-indigo-600 text-white'
                            : theme.isDark
                            ? 'bg-white/15 text-white'
                            : 'bg-stone-900 text-white'
                          : theme.isDark
                          ? 'hover:bg-white/10'
                          : 'hover:bg-stone-100'
                      }`}
                    >
                      <div className="mt-0.5 shrink-0">
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-xs font-semibold truncate">
                            {agent.number} {agent.shortName}
                          </span>
                          {locked && <Lock className="w-3 h-3 text-amber-400 shrink-0" />}
                        </div>
                        <p className="text-[10px] opacity-70 line-clamp-1">{agent.description}</p>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Direct Upload Actions inside "+" */}
              <div className="mt-2.5 pt-2 border-t border-current/10 grid grid-cols-2 gap-1.5">
                <button
                  onClick={handleAttachFoodPhoto}
                  className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-xl text-[11px] font-medium cursor-pointer ${
                    theme.isDark ? 'bg-orange-500/15 text-orange-300 hover:bg-orange-500/25' : 'bg-orange-50 text-orange-800 hover:bg-orange-100'
                  }`}
                >
                  <Camera className="w-3.5 h-3.5" /> Attach Food Photo
                </button>
                <button
                  onClick={handleUploadMockPdf}
                  className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-xl text-[11px] font-medium cursor-pointer ${
                    theme.isDark ? 'bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25' : 'bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                  }`}
                >
                  <Upload className="w-3.5 h-3.5" /> Upload RAG PDF
                </button>
              </div>
            </div>
          )}

          {/* Active Specialized Agent Pill + Attached Food Chip + Recording Indicator */}
          <div className="flex flex-wrap items-center gap-1.5 mb-2">
            {currentAgentObj && (
              <span
                className={`inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full text-xs font-medium ${
                  variant === 3
                    ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-400/40'
                    : variant === 4
                    ? 'bg-indigo-100 text-indigo-800'
                    : theme.isDark
                    ? 'bg-white/10 text-white'
                    : 'bg-stone-900 text-white'
                }`}
              >
                <ActiveIcon className="w-3.5 h-3.5" />
                <span>
                  {currentAgentObj.number} {currentAgentObj.name}
                </span>
                <button
                  onClick={() => setActiveAgent('general')}
                  title="Remove agent pill (return to General Hub)"
                  className="p-0.5 rounded-full hover:bg-black/20 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            )}

            {/* Agent 01 GPS Chip */}
            {activeAgent === 'weather' && (
              <button
                onClick={() => setGpsEnabled((g) => !g)}
                title="Toggle browser GPS sharing"
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-mono transition cursor-pointer ${
                  gpsEnabled
                    ? theme.isDark
                      ? 'bg-sky-500/15 text-sky-300 border border-sky-400/30'
                      : 'bg-sky-50 text-sky-700 border border-sky-200'
                    : theme.pillIdle
                }`}
              >
                <MapPin className="w-3 h-3" />
                <span>{gpsEnabled ? `${gpsCoords.city} ${gpsCoords.lat}, ${gpsCoords.lon}` : 'GPS Off'}</span>
              </button>
            )}

            {/* Pending Food Photo Attachment Pill */}
            {pendingFoodPhoto && (
              <span
                className={`inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full text-[11px] font-medium ${
                  theme.isDark ? 'bg-orange-500/20 text-orange-200' : 'bg-orange-100 text-orange-800'
                }`}
              >
                <Camera className="w-3 h-3" /> meal_photo.jpg
                <button onClick={() => setPendingFoodPhoto(false)} className="p-0.5 cursor-pointer">
                  <X className="w-3 h-3" />
                </button>
              </span>
            )}

            {/* Active Voice Recording Pulse */}
            {isRecording && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-rose-500 text-white animate-pulse">
                <Radio className="w-3 h-3" /> Recording audio (1.5s)...
              </span>
            )}
          </div>

          {/* Textarea Input */}
          <textarea
            rows={1}
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSendMessage();
              }
            }}
            placeholder={
              isCurrentAgentGated
                ? `Unlock ${currentAgentObj.name} via Google Sign-In or Demo Sandbox above...`
                : currentAgentObj
                ? `Ask ${currentAgentObj.name}...`
                : 'Message any of the 9 agents, or click + to pick a mode...'
            }
            className={`w-full resize-none bg-transparent text-sm px-1 py-1 focus:outline-none max-h-28 ${
              theme.isDark ? 'placeholder:text-neutral-500 text-white' : 'placeholder:text-stone-400 text-stone-900'
            }`}
          />

          {/* Bottom Composer Action Row */}
          <div className="flex items-center justify-between gap-2 mt-2 pt-1.5 border-t border-current/5">
            {/* Left Controls: "+" button + Optional Toggles (Web Search 08, RAG 07, Auto-Speak 06) */}
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                onClick={() => setPlusMenuOpen((o) => !o)}
                title="Switch Agent Mode or Attach Files (+)"
                className={`w-8 h-8 rounded-full flex items-center justify-center transition cursor-pointer ${
                  plusMenuOpen ? theme.pillActive : theme.pillIdle
                }`}
              >
                <Plus className={`w-4 h-4 transition-transform ${plusMenuOpen ? 'rotate-45' : ''}`} />
              </button>

              {/* Agent 08: Web Search ON/OFF */}
              <button
                onClick={() => setToggles((t) => ({ ...t, webSearch: !t.webSearch }))}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                  toggles.webSearch
                    ? variant === 3
                      ? 'bg-sky-500/20 text-sky-300 border border-sky-400/50'
                      : 'bg-sky-500 text-white'
                    : theme.pillIdle
                }`}
              >
                <Globe className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Search</span>
              </button>

              {/* Agent 07: RAG Docs ON/OFF */}
              <button
                onClick={toggleRag}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                  toggles.rag
                    ? variant === 3
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/50'
                      : 'bg-emerald-600 text-white'
                    : theme.pillIdle
                }`}
              >
                <FileText className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">RAG</span>
                <span className="text-[10px] opacity-80">({ragDocs.filter((d) => d.active).length})</span>
              </button>

              {/* Manage Docs quick chip when RAG is ON */}
              {toggles.rag && (
                <button
                  onClick={() => {
                    setRightPanelTab('rag');
                    setRightPanelOpen(true);
                  }}
                  className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-full text-[11px] font-medium cursor-pointer ${theme.pillIdle}`}
                >
                  Docs
                </button>
              )}

              {/* Agent 06: Optional Auto-Speak Reply Toggle */}
              <button
                onClick={() => setToggles((t) => ({ ...t, voiceAutoSpeak: !t.voiceAutoSpeak }))}
                title="Toggle optional spoken playback on replies"
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                  toggles.voiceAutoSpeak
                    ? variant === 3
                      ? 'bg-violet-500/20 text-violet-300 border border-violet-400/50'
                      : 'bg-violet-600 text-white'
                    : theme.pillIdle
                }`}
              >
                {toggles.voiceAutoSpeak ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                <span className="hidden md:inline">Speak</span>
              </button>
            </div>

            {/* Right Controls: Mic (Agent 06) + Send */}
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                onClick={handleMicClick}
                title="Agent 06: Turn-based Voice Input (simulates 1.5s recording)"
                className={`w-8 h-8 rounded-full flex items-center justify-center transition cursor-pointer ${
                  isRecording
                    ? 'bg-rose-500 text-white ring-4 ring-rose-500/30 animate-pulse'
                    : theme.pillIdle
                }`}
              >
                <Mic className="w-4 h-4" />
              </button>

              <button
                onClick={() => handleSendMessage()}
                disabled={!inputText.trim() || isLoading}
                title="Send to Flask POST /api/chat"
                className={`h-8 px-3 rounded-full flex items-center gap-1.5 text-xs font-semibold transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${theme.sendBtn}`}
              >
                <Send className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Send</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  };

  // ============================================================================
  // 9. FLOATING BOTTOM PROTOTYPE BAR + EXPANDABLE STATE INSPECTOR
  // ============================================================================

  const renderPrototypeBar = () => {
    const totalMessages = Object.values(threadsByAgent).reduce((acc, arr) => acc + arr.length, 0);

    return (
      <div className="fixed bottom-2.5 left-1/2 -translate-x-1/2 z-50 w-[min(96vw,880px)] pointer-events-none">
        {/* Expandable Inspect UI State Popover */}
        {stateInspectorOpen && (
          <div className="pointer-events-auto mb-2 rounded-2xl bg-slate-950/95 text-slate-100 border border-slate-700/80 shadow-2xl backdrop-blur-xl overflow-hidden">
            <div className="px-4 py-2.5 bg-slate-900 border-b border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-mono">
                <Eye className="w-3.5 h-3.5 text-cyan-400" />
                <span className="font-semibold text-white">LIVE UI STATE & FLASK /api/chat PAYLOAD</span>
              </div>
              <button
                onClick={() => setStateInspectorOpen(false)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="p-3.5 grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[50vh] overflow-y-auto text-[11px] font-mono">
              {/* Column 1: Surfaced UI State */}
              <div className="space-y-2">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Surfaced React State</div>
                <pre className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 text-emerald-300 overflow-x-auto leading-relaxed">
{JSON.stringify(
  {
    variant: `${variant} (${VARIANTS[variant - 1].name})`,
    urlParam: `?variant=${variant}`,
    activeAgent,
    toggles,
    authMode: authMode === 'oauth' ? 'oauth (Google Signed In)' : `public (${freeRemaining}/5 free left)`,
    sandboxUnlocked,
    rightPanel: { open: rightPanelOpen, activeTab: rightPanelTab },
    threadCount: Object.keys(threadsByAgent).length,
    totalMessages,
    activeThreadMessages: currentMessages.length,
  },
  null,
  2
)}
                </pre>
              </div>

              {/* Column 2: Exact JSON Payload for Flask POST /api/chat */}
              <div className="space-y-2">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Next Flask Request Contract</div>
                <pre className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 text-cyan-300 overflow-x-auto leading-relaxed">
{JSON.stringify(liveFlaskPayload, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        )}

        {/* Floating Bottom Bar */}
        <div className="pointer-events-auto mx-auto flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 rounded-2xl bg-slate-950/92 text-slate-100 border border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.4)] backdrop-blur-xl">
          {/* Prototype Marker */}
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-amber-400/15 border border-amber-400/35 text-amber-300 text-[10px] font-mono font-semibold tracking-wider">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
              THROWAWAY UI PROTOTYPE
            </span>
          </div>

          {/* 4 Variant Switcher Buttons */}
          <div className="flex items-center gap-1 overflow-x-auto">
            {VARIANTS.map((v) => {
              const active = variant === v.id;
              return (
                <button
                  key={v.id}
                  onClick={() => setVariant(v.id)}
                  title={`${v.name} (?variant=${v.id})`}
                  className={`px-2.5 py-1 rounded-xl text-[11px] font-medium transition whitespace-nowrap cursor-pointer ${
                    active
                      ? 'bg-white text-slate-950 font-semibold shadow-sm'
                      : 'text-slate-300 hover:bg-white/10'
                  }`}
                >
                  {v.short}
                </button>
              );
            })}
          </div>

          {/* Inspect UI State Toggle */}
          <button
            onClick={() => setStateInspectorOpen((o) => !o)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-[11px] font-mono transition cursor-pointer ${
              stateInspectorOpen
                ? 'bg-cyan-400 text-slate-950 font-semibold'
                : 'bg-white/10 text-cyan-300 hover:bg-white/15'
            }`}
          >
            <Eye className="w-3.5 h-3.5" />
            <span>Inspect State</span>
            {stateInspectorOpen ? <ChevronDown className="w-3 h-3" /> : <ChevronUp className="w-3 h-3" />}
          </button>
        </div>
      </div>
    );
  };

  // ============================================================================
  // 10. MAIN RENDER (Shell with Reserved Bottom Clearance Above Prototype Bar)
  // ============================================================================

  return (
    <div className={`h-screen w-full flex flex-col overflow-hidden transition-colors duration-300 ${theme.rootBg}`}>
      {/* Toast feedback pill */}
      {toastNotice && (
        <div className="fixed top-4 left-1/2 -translate-x-1/2 z-50 px-3.5 py-2 rounded-full bg-slate-900/95 text-white text-xs font-medium shadow-xl border border-white/15 flex items-center gap-2">
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          <span>{toastNotice}</span>
        </div>
      )}

      {/* Main Application Shell — pb-16 cleanly reserves space for the floating bottom bar so composer is never blocked */}
      <div className="flex-1 min-h-0 flex overflow-hidden pb-16 sm:pb-14">
        {/* Left Sidebar / Rail */}
        {renderSidebar()}

        {/* Center Main Stage */}
        <div
          className={`flex-1 min-w-0 flex flex-col overflow-hidden ${
            variant === 4 ? 'my-3 mx-3 rounded-3xl bg-white/40 backdrop-blur-md border border-white/75 shadow-[0_8px_32px_rgba(15,23,42,0.05)]' : ''
          }`}
        >
          {/* Top Header */}
          <header
            className={`px-3.5 sm:px-5 py-2.5 flex items-center justify-between gap-2 shrink-0 ${
              variant === 4 ? 'border-b border-white/70 bg-white/45 rounded-t-3xl' : theme.headerBg
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                onClick={() => setMobileSidebarOpen(true)}
                className={`lg:hidden p-2 rounded-xl cursor-pointer ${theme.pillIdle}`}
                aria-label="Open agents sidebar"
              >
                <Menu className="w-4 h-4" />
              </button>

              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h1 className={`text-sm sm:text-base truncate ${theme.headingFont}`}>
                    {currentAgentObj
                      ? `${currentAgentObj.number} · ${currentAgentObj.name}`
                      : '9-Agent AI Hub'}
                  </h1>
                  {variant === 3 && (
                    <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 border border-slate-700 text-[10px] font-mono text-cyan-400">
                      POST /api/chat
                    </span>
                  )}
                  {variant === 2 && (
                    <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[10px] font-medium text-emerald-800">
                      React + Flask
                    </span>
                  )}
                </div>
                {variant === 3 && (
                  <div className="hidden sm:flex items-center gap-3 text-[10px] font-mono text-slate-400 mt-0.5">
                    <span>GPS: {gpsEnabled ? `${gpsCoords.lat},${gpsCoords.lon}` : 'OFF'}</span>
                    <span>RAG: {toggles.rag ? 'ON' : 'OFF'}</span>
                    <span>WEB: {toggles.webSearch ? 'ON' : 'OFF'}</span>
                  </div>
                )}
              </div>
            </div>

            {/* Right Header Controls: Tiered Access Simulator + Workspace Panel Toggle */}
            <div className="flex items-center gap-2 shrink-0">
              {/* Auth Tier Switcher */}
              <div className="flex items-center gap-1">
                <button
                  onClick={() => {
                    const next = authMode === 'public' ? 'oauth' : 'public';
                    setAuthMode(next);
                    if (next === 'public') setSandboxUnlocked(false);
                    triggerToast(
                      next === 'oauth'
                        ? 'Switched to Signed In (Google OAuth)'
                        : 'Switched to Public Visitor mode'
                    );
                  }}
                  title="Toggle Tiered Public Access Simulator"
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-medium transition cursor-pointer ${
                    authMode === 'oauth'
                      ? theme.isDark
                        ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/35'
                        : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                      : theme.isDark
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/35'
                      : 'bg-amber-50 text-amber-900 border border-amber-200'
                  }`}
                >
                  {authMode === 'oauth' ? (
                    <>
                      <Unlock className="w-3 h-3" />
                      <span className="hidden sm:inline">Signed In (Google OAuth)</span>
                      <span className="sm:hidden">OAuth</span>
                    </>
                  ) : (
                    <>
                      <Shield className="w-3 h-3" />
                      <span className="hidden sm:inline">Public Visitor ({freeRemaining}/5 free)</span>
                      <span className="sm:hidden">Public {freeRemaining}/5</span>
                    </>
                  )}
                </button>

                {authMode === 'public' && freeRemaining === 0 && (
                  <button
                    onClick={() => setFreeRemaining(5)}
                    title="Reset free public demo turns"
                    className={`px-2 py-1.5 rounded-full text-[10px] font-medium cursor-pointer ${theme.pillIdle}`}
                  >
                    Reset
                  </button>
                )}
              </div>

              {/* Right Workspace Panel Toggle */}
              <button
                onClick={() => setRightPanelOpen((o) => !o)}
                title="Toggle Right Workspace Panel (Sheets / RAG / Code)"
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                  rightPanelOpen ? theme.pillActive : theme.pillIdle
                }`}
              >
                <PanelRight className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Workspace</span>
              </button>
            </div>
          </header>

          {/* Scrollable Chat Thread */}
          <main className="flex-1 overflow-y-auto px-3 sm:px-5 py-4 sm:py-6">
            <div className={`mx-auto ${variant === 3 ? 'max-w-4xl' : 'max-w-3xl'} space-y-5`}>
              {/* Inline Gating Banner (Public Visitor on Agent 02, 03, or 05) */}
              {renderGatingBanner()}

              {/* Editorial Studio Banner Intro on Variant 2 */}
              {variant === 2 && (
                <div className="pb-2 border-b border-stone-200/80 flex items-center justify-between">
                  <div>
                    <p className="text-[11px] uppercase tracking-widest text-stone-400">
                      Isolated Agent Thread
                    </p>
                    <h2 className="font-serif text-lg text-stone-900">
                      {currentAgentObj ? currentAgentObj.description : 'Unified Multi-Agent Workspace'}
                    </h2>
                  </div>
                  <span className="text-[11px] px-2.5 py-1 rounded-full bg-stone-100 text-stone-600 border border-stone-200">
                    {currentMessages.length} messages
                  </span>
                </div>
              )}

              {/* Message List */}
              {currentMessages.map((msg) => {
                const isUser = msg.role === 'user';
                return (
                  <div
                    key={msg.id}
                    className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                  >
                    <div className={`${isUser ? 'max-w-[85%] sm:max-w-[75%]' : 'w-full max-w-[95%] sm:max-w-[88%]'}`}>
                      {/* Mission Control Telemetry Trace Header */}
                      {variant === 3 && (
                        <div
                          className={`flex items-center gap-2 mb-1 text-[10px] font-mono ${
                            isUser ? 'justify-end text-indigo-300' : 'text-cyan-400'
                          }`}
                        >
                          <span>{isUser ? 'USER_INPUT' : `AGENT_${currentAgentObj?.number || '00'}_OUT`}</span>
                          <span className="text-slate-600">·</span>
                          <span className="text-slate-500">{msg.timestamp}</span>
                        </div>
                      )}

                      <div className={`flex items-start gap-3 ${isUser ? 'justify-end' : ''}`}>
                        {/* Assistant Avatar on Variants 1 & 4 */}
                        {!isUser && (variant === 1 || variant === 4) && (
                          <div
                            className={`w-7 h-7 rounded-full shrink-0 flex items-center justify-center mt-0.5 ${
                              variant === 1
                                ? 'bg-white/10 border border-white/15 text-emerald-400'
                                : 'bg-gradient-to-br from-indigo-500 to-sky-500 text-white shadow-sm'
                            }`}
                          >
                            {currentAgentObj ? (
                              <currentAgentObj.icon className="w-3.5 h-3.5" />
                            ) : (
                              <Sparkles className="w-3.5 h-3.5" />
                            )}
                          </div>
                        )}

                        <div className={`min-w-0 ${isUser ? theme.userBubble : `${theme.botBubble} flex-1`}`}>
                          {!isUser && msg.meta?.badge && variant !== 3 && (
                            <div className={`text-[10px] font-medium mb-1 ${theme.mutedText}`}>
                              {msg.meta.badge}
                            </div>
                          )}
                          <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                          {renderMessageCards(msg)}
                        </div>
                      </div>

                      {variant !== 3 && (
                        <div
                          className={`text-[10px] mt-1 px-1 ${theme.mutedText} ${
                            isUser ? 'text-right' : variant === 1 || variant === 4 ? 'pl-10' : ''
                          }`}
                        >
                          {msg.timestamp}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {/* 700ms Loading Indicator */}
              {isLoading && (
                <div className="flex items-start gap-3">
                  <div
                    className={`inline-flex items-center gap-2.5 px-4 py-2.5 rounded-2xl text-xs font-medium ${theme.cardSurface}`}
                  >
                    <RefreshCw className={`w-3.5 h-3.5 animate-spin ${theme.accentText}`} />
                    <span>{loadingLabel}</span>
                  </div>
                </div>
              )}

              <div ref={chatEndRef} />
            </div>
          </main>

          {/* Bottom Composer Area */}
          {renderComposer()}
        </div>

        {/* Collapsible Right-Side Workspace Panel */}
        {renderRightPanel()}
      </div>

      {/* Floating Bottom Throwaway Prototype Bar & State Inspector */}
      {renderPrototypeBar()}
    </div>
  );
}