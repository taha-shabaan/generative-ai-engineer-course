// 9-Agent AI Hub — Finalized Slate Shell (Dark: Slate / Light: Editorial)
// Prototype for Cloud/Local Model Picker, Per-Turn Attribution & Chronological Per-User Thread History

import { useState, useEffect, useRef, useMemo } from 'react';
import {
  Plus,
  Mic,
  AudioLines,
  Globe,
  FileText,
  Volume2,
  VolumeX,
  Send,
  Sparkles,
  Lock,
  Unlock,
  Shield,
  X,
  PanelRight,
  Upload,
  MapPin,
  Menu,
  RefreshCw,
  Radio,
  Camera,
  Sun,
  Moon,
  Eye,
  Cloud,
  Cpu,
  AlertTriangle,
  WifiOff,
} from 'lucide-react';
import {
  CODE_ARTIFACTS,
  INITIAL_RAG_DOCS,
  INITIAL_SHEETS_ROWS,
  INITIAL_THREAD_RECORDS,
  MODEL_CATALOG,
  OAUTH_USER_ID,
  SPECIALIZED_AGENTS,
  VISITOR_ID,
} from './mockData';
import { getHubTheme } from './themes';
import { MessageCards } from './MessageCards';
import { WorkspacePanel } from './WorkspacePanel';
import { StateInspectorModal } from './StateInspectorModal';
import { ModelPickerDropdown, getCompatibilityIssue } from './ModelPickerDropdown';
import { SidebarThreadList } from './SidebarThreadList';
import type {
  AgentId,
  AuthMode,
  ChatMessage,
  ComposerToggles,
  LocalRuntimeStatus,
  MessageMeta,
  ProviderSelection,
  RagDoc,
  RightPanelTab,
  SheetRow,
  ThemeMode,
  ThreadRecord,
} from './types';

const GUEST_TURN_LIMIT = 15;
const GUEST_THREAD_LIMIT = 5;

function summarizeThreadTitle(prompt: string, agentLabel?: string): string {
  const stopWords = new Set(['the', 'a', 'an', 'in', 'on', 'for', 'to', 'of', 'with', 'this', 'my', 'and', 'or']);
  const words = prompt
    .replace(/[^\w\s-]/g, ' ')
    .split(/\s+/)
    .filter((w) => w.length > 1 && !stopWords.has(w.toLowerCase()));
  const picked = (words.length >= 4 ? words : prompt.trim().split(/\s+/)).slice(0, 5);
  const base = picked.join(' ');
  if (!base) return agentLabel ? `${agentLabel} Summary` : 'Hub Discussion';
  return base.charAt(0).toUpperCase() + base.slice(1);
}

function readInitialTheme(): ThemeMode {
  try {
    const param = new URLSearchParams(window.location.search).get('theme');
    if (param === 'light' || param === 'dark') return param;
    const saved = window.localStorage.getItem('aihub_theme');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // ignore storage/URL errors
  }
  return 'dark';
}

export function PrototypeHubPage() {
  const [themeMode, setThemeMode] = useState<ThemeMode>(readInitialTheme);
  const theme = useMemo(() => getHubTheme(themeMode), [themeMode]);

  useEffect(() => {
    try {
      window.localStorage.setItem('aihub_theme', themeMode);
      const url = new URL(window.location.href);
      url.searchParams.delete('variant');
      url.searchParams.set('theme', themeMode);
      window.history.replaceState(null, '', url.toString());
    } catch {
      // safe fallback
    }
  }, [themeMode]);

  // --- Tiered Visitor Identity & Multi-Thread History ---
  const [authMode, setAuthMode] = useState<AuthMode>('public');
  const [freeRemaining, setFreeRemaining] = useState(13);
  const [sandboxUnlocked, setSandboxUnlocked] = useState(false);
  const [mergedGuestCount, setMergedGuestCount] = useState(0);

  const [threads, setThreads] = useState<ThreadRecord[]>(INITIAL_THREAD_RECORDS);
  const [activeThreadId, setActiveThreadId] = useState<string>(INITIAL_THREAD_RECORDS[0].id);

  // --- Cloud / Local Multi-Model Runtime ---
  const [localRuntimeStatus, setLocalRuntimeStatus] = useState<LocalRuntimeStatus>('online');
  const [providers, setProviders] = useState<ProviderSelection>({
    llm: 'gemini-2.5-flash',
    vectorStore: 'pinecone',
    visionImage: 'gemini-imagen-3',
  });

  // Composer & Capabilities
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [loadingLabel, setLoadingLabel] = useState('Thinking...');
  const [toggles, setToggles] = useState<ComposerToggles>({
    voiceAutoSpeak: false,
    rag: false,
    webSearch: true,
  });

  // Voice & Agent Attachments
  const [isRecording, setIsRecording] = useState(false);
  const [isVoiceSheetOpen, setIsVoiceSheetOpen] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [gpsEnabled, setGpsEnabled] = useState(true);
  const gpsCoords = { city: 'Cairo, EG', lat: 30.04, lon: 31.23 };
  const [pendingFoodPhoto, setPendingFoodPhoto] = useState(false);

  // Right-side Collapsible Workspace Panel (Sheets 03, RAG 07, Code 09)
  const [rightPanelOpen, setRightPanelOpen] = useState(false);
  const [rightPanelTab, setRightPanelTab] = useState<RightPanelTab>('sheets');
  const [sheetRows, setSheetRows] = useState<SheetRow[]>(INITIAL_SHEETS_ROWS);
  const [ragDocs, setRagDocs] = useState<RagDoc[]>(INITIAL_RAG_DOCS);
  const [codeTab, setCodeTab] = useState<string>(CODE_ARTIFACTS[0].id);
  const [copiedCode, setCopiedCode] = useState(false);

  // UI Popovers & Drawers
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [stateInspectorOpen, setStateInspectorOpen] = useState(false);
  const [toastNotice, setToastNotice] = useState<string | null>(null);

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const plusMenuRef = useRef<HTMLDivElement | null>(null);
  const timersRef = useRef<number[]>([]);

  const scheduleTimer = (fn: () => void, ms: number) => {
    const id = window.setTimeout(fn, ms);
    timersRef.current.push(id);
    return id;
  };

  useEffect(() => {
    return () => {
      timersRef.current.forEach((id) => window.clearTimeout(id));
    };
  }, []);

  const currentOwnerId = authMode === 'oauth' ? OAUTH_USER_ID : VISITOR_ID;

  const ownerThreads = useMemo(
    () => threads.filter((t) => t.ownerId === currentOwnerId),
    [threads, currentOwnerId]
  );

  const activeThread = useMemo(
    () => ownerThreads.find((t) => t.id === activeThreadId) ?? ownerThreads[0] ?? null,
    [ownerThreads, activeThreadId]
  );

  const activeAgent: AgentId = activeThread?.agentId ?? 'general';
  const currentAgentObj = useMemo(
    () => SPECIALIZED_AGENTS.find((a) => a.id === activeAgent) || null,
    [activeAgent]
  );

  const activeModel = useMemo(
    () => MODEL_CATALOG.find((m) => m.id === providers.llm) ?? MODEL_CATALOG[0],
    [providers.llm]
  );

  const currentMessages = activeThread?.messages ?? [];

  const isCurrentAgentGated =
    currentAgentObj?.access === 'gated' && authMode === 'public' && !sandboxUnlocked;
  const hasSentTurn = activeThread ? activeThread.messages.some((m) => m.role === 'user') : false;

  const compatibilityIssue = getCompatibilityIssue(activeModel, currentAgentObj, pendingFoodPhoto);
  const isLocalOfflineBlocked = activeModel.tier === 'local' && localRuntimeStatus === 'offline';
  const isGuestQuotaExhausted = authMode === 'public' && freeRemaining <= 0;

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [currentMessages.length, isLoading, activeThread?.id]);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (plusMenuRef.current && !plusMenuRef.current.contains(e.target as Node)) {
        setPlusMenuOpen(false);
      }
    }
    if (plusMenuOpen) {
      document.addEventListener('mousedown', handleOutside);
    }
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [plusMenuOpen]);

  const triggerToast = (msg: string) => {
    setToastNotice(msg);
    scheduleTimer(() => {
      setToastNotice((prev) => (prev === msg ? null : prev));
    }, 2800);
  };

  // Sign in with Google merges all guest visitor_id threads into OAuth account
  const handleSignInWithGoogle = () => {
    if (authMode === 'oauth') return;
    const guestThreads = threads.filter((t) => t.ownerId === VISITOR_ID);
    const mergeCount = guestThreads.length;
    if (mergeCount > 0) {
      setThreads((prev) =>
        prev.map((t) =>
          t.ownerId === VISITOR_ID
            ? { ...t, ownerType: 'oauth', ownerId: OAUTH_USER_ID, mergedFromVisitor: true }
            : t
        )
      );
      setMergedGuestCount((c) => c + mergeCount);
    }
    setAuthMode('oauth');
    triggerToast(
      mergeCount > 0
        ? `Signed in · Merged ${mergeCount} guest thread${mergeCount > 1 ? 's' : ''} into Google OAuth`
        : 'Signed in via Google OAuth (HttpOnly session)'
    );
  };

  const handleToggleAuthMode = () => {
    if (authMode === 'public') {
      handleSignInWithGoogle();
      return;
    }
    setAuthMode('public');
    setSandboxUnlocked(false);
    const hasGuestThread = threads.some((t) => t.ownerId === VISITOR_ID);
    if (!hasGuestThread) {
      const freshGuest: ThreadRecord = {
        id: `thr_vis_${Date.now()}`,
        ownerType: 'public',
        ownerId: VISITOR_ID,
        agentId: 'weather',
        title: 'New Guest Session · Weather',
        isPinned: false,
        timeBucket: 'today',
        updatedAtLabel: 'Just now',
        lastModelId: providers.llm,
        messages: [
          {
            id: `g-boot-${Date.now()}`,
            role: 'assistant',
            timestamp: 'Just now',
            agentId: 'weather',
            modelProfileId: providers.llm,
            latencyMs: 620,
            text: 'Fresh Guest Sandbox active (signed HttpOnly cookie hub_visitor_id). Up to 15 turns/24h & 5 threads auto-merge on Google OAuth.',
            meta: { badge: `Guest Sandbox · ${VISITOR_ID}` },
          },
        ],
      };
      setThreads((prev) => [freshGuest, ...prev]);
      setActiveThreadId(freshGuest.id);
    } else {
      const firstGuest = threads.find((t) => t.ownerId === VISITOR_ID);
      if (firstGuest) setActiveThreadId(firstGuest.id);
    }
    triggerToast(`Switched to Public Visitor (${VISITOR_ID})`);
  };

  const handleSelectThread = (threadId: string) => {
    setActiveThreadId(threadId);
    setMobileSidebarOpen(false);
    const target = threads.find((t) => t.id === threadId);
    if (target) {
      const agent = SPECIALIZED_AGENTS.find((a) => a.id === target.agentId);
      if (agent?.autoPanel) {
        setRightPanelTab(agent.autoPanel);
      }
      setProviders((p) => ({ ...p, llm: target.lastModelId }));
    }
  };

  const handleNewChat = (agentOverride?: AgentId) => {
    if (authMode === 'public' && ownerThreads.length >= GUEST_THREAD_LIMIT) {
      triggerToast(`429 RATE_LIMITED · Guest cap reached (${GUEST_THREAD_LIMIT} active threads). Sign in with Google or delete one.`);
      return;
    }
    const targetAgent = agentOverride ?? 'general';
    const agentObj = SPECIALIZED_AGENTS.find((a) => a.id === targetAgent) ?? null;
    const newId = `thr_${Date.now()}`;
    const starter: ThreadRecord = {
      id: newId,
      ownerType: authMode,
      ownerId: currentOwnerId,
      agentId: targetAgent,
      title: agentObj ? `New ${agentObj.shortName} Thread` : 'New Hub Conversation',
      isPinned: false,
      timeBucket: 'today',
      updatedAtLabel: 'Just now',
      lastModelId: activeModel.id,
      messages: [
        {
          id: `init-${Date.now()}`,
          role: 'assistant',
          timestamp: 'Just now',
          agentId: targetAgent,
          modelProfileId: activeModel.id,
          latencyMs: 410,
          text: agentObj
            ? `Isolated thread bound to ${agentObj.number} · ${agentObj.name} using ${activeModel.label} (${activeModel.tier === 'cloud' ? 'Cloud' : activeModel.provider}).`
            : `Fresh 9-Agent Hub thread started with ${activeModel.label}. Switch Cloud or Local models anytime mid-thread.`,
          meta: { badge: `Thread ${newId.slice(-6)} · Clean Context` },
        },
      ],
    };
    setThreads((prev) => [starter, ...prev]);
    setActiveThreadId(newId);
    setMobileSidebarOpen(false);
    setPlusMenuOpen(false);
    if (agentObj?.autoPanel) {
      setRightPanelTab(agentObj.autoPanel);
      setRightPanelOpen(true);
    }
    triggerToast(`Created new thread (${starter.title})`);
  };

  const handleSelectAgentMode = (agentId: AgentId) => {
    setPlusMenuOpen(false);
    setMobileSidebarOpen(false);
    if (!activeThread || hasSentTurn || (activeThread.agentId !== 'general' && activeThread.agentId !== agentId)) {
      handleNewChat(agentId);
      return;
    }
    setThreads((prev) =>
      prev.map((t) => (t.id === activeThread.id ? { ...t, agentId } : t))
    );
    const found = SPECIALIZED_AGENTS.find((a) => a.id === agentId);
    if (found?.autoPanel) {
      setRightPanelTab(found.autoPanel);
      setRightPanelOpen(true);
    }
  };

  const handleTogglePin = (threadId: string) => {
    setThreads((prev) =>
      prev.map((t) => (t.id === threadId ? { ...t, isPinned: !t.isPinned } : t))
    );
  };

  const handleRenameThread = (threadId: string, newTitle: string) => {
    setThreads((prev) =>
      prev.map((t) => (t.id === threadId ? { ...t, title: newTitle, isTitleCustom: true } : t))
    );
    triggerToast('Thread renamed (is_title_custom=true) via PATCH /api/threads/:id');
  };

  const handleDeleteThread = (threadId: string) => {
    setThreads((prev) => {
      const remaining = prev.filter((t) => t.id !== threadId);
      if (activeThread?.id === threadId) {
        const nextOwnerThread = remaining.find((t) => t.ownerId === currentOwnerId);
        if (nextOwnerThread) setActiveThreadId(nextOwnerThread.id);
      }
      return remaining;
    });
    triggerToast('Deleted thread & PostgresSaver checkpoint');
  };

  const handleSelectModel = (modelId: string) => {
    const picked = MODEL_CATALOG.find((m) => m.id === modelId);
    setProviders((p) => ({ ...p, llm: modelId }));
    if (picked) {
      triggerToast(`Active model switched to ${picked.label} (${picked.provider})`);
    }
  };

  const handleProbeLocalRuntime = () => {
    setLocalRuntimeStatus('probing');
    scheduleTimer(() => {
      setLocalRuntimeStatus('online');
      triggerToast('GET /api/models · Discovered 5 Local models (Ollama / LM Studio / vLLM)');
    }, 850);
  };

  const handleToggleLocalOffline = () => {
    setLocalRuntimeStatus((cur) => {
      const next = cur === 'offline' ? 'online' : 'offline';
      triggerToast(
        next === 'offline'
          ? 'Simulated local runtime offline (ENV_LOCAL_LLM_BASE_URL unreachable)'
          : 'Local runtime back online (30s cache refreshed)'
      );
      return next;
    });
  };

  const toggleRag = () => {
    const next = !toggles.rag;
    setToggles((t) => ({ ...t, rag: next }));
    if (next) setRightPanelTab('rag');
  };

  const handleMicClick = () => {
    if (isRecording || isLoading) return;
    setIsRecording(true);
    scheduleTimer(() => {
      setIsRecording(false);
      const transcript =
        currentAgentObj?.voiceTranscript ||
        'Give me a quick overview of what all 9 agents in this hub can do.';
      setInputText(transcript);
      triggerToast('Voice transcribed via /api/voice/transcribe');
    }, 1500);
  };

  const handleAttachFoodPhoto = () => {
    if (activeAgent !== 'food') {
      handleSelectAgentMode('food');
    }
    setPendingFoodPhoto(true);
    setPlusMenuOpen(false);
    if (!inputText.trim()) {
      setInputText('Analyze calories and macros in this grilled chicken bowl.');
    }
    triggerToast('Attached food photo via /api/upload (img_food_04)');
  };

  const handleUploadMockPdf = () => {
    const num = ragDocs.length + 1;
    const newDoc: RagDoc = {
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
    triggerToast(`Indexed ${newDoc.name} into ${providers.vectorStore} via /api/rag/upload`);
  };

  const handleSheetCellChange = (rowId: number, field: 'service' | 'monthly', value: string) => {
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
        service: `Ollama Local Node #${nextId}`,
        category: 'Self-Hosted LLM',
        monthly: '$0',
        status: 'Active',
      },
    ]);
  };

  const handleCopyCode = () => {
    const target = CODE_ARTIFACTS.find((f) => f.id === codeTab);
    if (!target) return;
    try {
      navigator.clipboard?.writeText(target.code);
    } catch {
      // ignore in sandbox
    }
    setCopiedCode(true);
    scheduleTimer(() => setCopiedCode(false), 1800);
  };

  const activeAttachmentIds = useMemo(() => {
    const ids: string[] = [];
    if (toggles.rag) {
      ragDocs.filter((d) => d.active).forEach((d) => ids.push(d.id));
    }
    if (pendingFoodPhoto) ids.push('img_food_04');
    return ids;
  }, [toggles.rag, ragDocs, pendingFoodPhoto]);

  const liveBackendPayload = useMemo(
    () => ({
      endpoint: 'POST /api/chat (200 text/event-stream)',
      headers: {
        'Content-Type': 'application/json',
        credentials:
          authMode === 'oauth'
            ? `include (Google OAuth: ${OAUTH_USER_ID})`
            : `include (Signed HttpOnly Cookie hub_visitor_id=${VISITOR_ID})`,
      },
      body: {
        thread_id: activeThread?.id ?? 'thr_new',
        agent_id: activeAgent,
        model_profile_id: activeModel.id,
        model_tier: activeModel.tier,
        toggles: {
          rag: toggles.rag,
          webSearch: toggles.webSearch,
          voiceAutoSpeak: toggles.voiceAutoSpeak,
        },
        providers,
        message: inputText.trim() || '<user message>',
        attachment_ids: activeAttachmentIds,
        location:
          activeAgent === 'weather' && gpsEnabled
            ? { lat: gpsCoords.lat, lon: gpsCoords.lon }
            : null,
        sandbox_mode: authMode === 'public' && sandboxUnlocked,
      },
      sse_events: ['turn.started', 'token.delta', 'artifact.ready', 'turn.completed'],
    }),
    [
      authMode,
      activeThread?.id,
      activeAgent,
      activeModel.id,
      activeModel.tier,
      toggles,
      providers,
      inputText,
      activeAttachmentIds,
      gpsEnabled,
      sandboxUnlocked,
    ]
  );

  const handleSendMessage = (overrideText?: string) => {
    const text = (typeof overrideText === 'string' ? overrideText : inputText).trim();
    if (!text || isLoading || !activeThread) return;

    if (isCurrentAgentGated) {
      triggerToast('Sign in with Google or enable Demo Sandbox to run gated agents.');
      return;
    }

    if (isLocalOfflineBlocked) {
      triggerToast(`${activeModel.label} is offline. Switch to a Cloud model or retry local probe.`);
      return;
    }

    if (compatibilityIssue) {
      triggerToast(`${activeModel.label}: ${compatibilityIssue}. Use 1-click fallback above composer.`);
      return;
    }

    if (isGuestQuotaExhausted) {
      triggerToast(`429 RATE_LIMITED · Guest quota reached (0/${GUEST_TURN_LIMIT} turns). Sign in with Google to continue.`);
      return;
    }

    const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const hadFoodPhoto = pendingFoodPhoto;
    const threadIdSnapshot = activeThread.id;
    const activeAgentSnapshot = activeAgent;
    const modelSnapshot = activeModel;
    const togglesSnapshot = { ...toggles };
    const providersSnapshot = { ...providers };
    const activeDocNames = ragDocs.filter((d) => d.active).map((d) => d.name);
    const isFirstUserTurn = !activeThread.messages.some((m) => m.role === 'user');

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      timestamp: now,
      agentId: activeAgentSnapshot,
      text,
      meta: hadFoodPhoto ? { attachedFood: 'meal_upload_live.jpg' } : undefined,
    };

    setThreads((prev) =>
      prev.map((t) => {
        if (t.id !== threadIdSnapshot) return t;
        const shouldPreviewTitle = isFirstUserTurn && !t.isTitleCustom && text.length > 0;
        return {
          ...t,
          title: shouldPreviewTitle ? text.slice(0, 48) + (text.length > 48 ? '…' : '') : t.title,
          updatedAtLabel: now,
          timeBucket: 'today',
          lastModelId: modelSnapshot.id,
          messages: [...t.messages, userMsg],
        };
      })
    );

    setInputText('');
    setPendingFoodPhoto(false);
    setIsLoading(true);

    const tierLabel = modelSnapshot.tier === 'cloud' ? modelSnapshot.provider : `${modelSnapshot.provider} Local`;
    if (toggles.webSearch && toggles.rag) {
      setLoadingLabel(`${modelSnapshot.label} · Searching web & ${providers.vectorStore}...`);
    } else if (toggles.webSearch) {
      setLoadingLabel(`${modelSnapshot.label} (${tierLabel}) · Searching web...`);
    } else if (toggles.rag) {
      setLoadingLabel(`${modelSnapshot.label} · Retrieving ${ragDocs.filter((d) => d.active).length} RAG PDFs...`);
    } else {
      setLoadingLabel(`Generating via ${modelSnapshot.label} (${tierLabel})...`);
    }

    if (authMode === 'public') {
      setFreeRemaining((c) => Math.max(0, c - 1));
    }

    const simDelayMs = modelSnapshot.tier === 'local' ? 1050 : 680;

    scheduleTimer(() => {
      const botId = `a-${Date.now()}`;
      let replyText = '';
      const meta: MessageMeta = {};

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
            ? `[${modelSnapshot.label}] GPS (${gpsCoords.lat}, ${gpsCoords.lon} · ${gpsCoords.city}): Clear skies continuing through tonight at 19°C, 0% rain chance, and gentle breeze.`
            : `[${modelSnapshot.label}] GPS paused — Egypt regional conditions show mild 23°C daytime highs.`;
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
          replyText = `Drafted via ${modelSnapshot.label} for "${text}". Ready to dispatch through Django's authenticated email worker.`;
          meta.emailCard = {
            to: 'team@company-demo.dev',
            subject: 'Automated Spreadsheet Report — Updated KPIs',
            status: authMode === 'oauth' ? 'Queued via Gmail OAuth' : 'Sandbox Preview',
            highlights: [
              `Synthesized with ${modelSnapshot.label} (${modelSnapshot.tier})`,
              `Vector Store (${providersSnapshot.vectorStore}): 94.2% hit ratio`,
              'Budget variance: -$12.40 under forecast',
            ],
          };
          break;
        case 'sheets':
          replyText = `[${modelSnapshot.label}] Synced with "Q4_AI_Hub_Tracker" in the right panel (${sheetRows.length} rows).`;
          meta.panelHint = 'sheets';
          break;
        case 'food':
          replyText = hadFoodPhoto
            ? `Scanned meal plate via ${modelSnapshot.label} (${modelSnapshot.capabilities.vision ? 'Multimodal Vision' : providersSnapshot.visionImage}): ~490 kcal with 39g lean protein.`
            : `[${modelSnapshot.label}] Estimated macro profile based on description. Use "+" → Attach Food Photo for visual plate scan.`;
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
          replyText = `Prompt engineered by ${modelSnapshot.label} and rendered via ${providersSnapshot.visionImage} for: "${text}".`;
          meta.imageCard = {
            title: text.slice(0, 44) + (text.length > 44 ? '…' : ''),
            model: providersSnapshot.visionImage,
            ratio: '16:9 · Portfolio HD',
            palette: 'Editorial Gradient',
          };
          break;
        case 'coding':
          replyText = `Updated multi-path code artifacts via ${modelSnapshot.label} (${tierLabel}) for "${text}". Inspect views.py, models.ts, and Live Preview in the right panel.`;
          meta.panelHint = 'code';
          break;
        default:
          replyText = `Processed via ${modelSnapshot.label} (${tierLabel}) for "${text}".${
            togglesSnapshot.webSearch ? ' Enriched with live Web Search context.' : ''
          }${togglesSnapshot.rag ? ` Grounded against ${activeDocNames.length} RAG docs.` : ''}`;
          break;
      }

      const botMsg: ChatMessage = {
        id: botId,
        role: 'assistant',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        agentId: activeAgentSnapshot,
        modelProfileId: modelSnapshot.id,
        latencyMs: simDelayMs,
        text: replyText,
        meta,
      };

      setThreads((prev) =>
        prev.map((t) => {
          if (t.id !== threadIdSnapshot) return t;
          const refinedTitle =
            isFirstUserTurn && !t.isTitleCustom
              ? summarizeThreadTitle(text, SPECIALIZED_AGENTS.find((a) => a.id === activeAgentSnapshot)?.shortName)
              : t.title;
          return {
            ...t,
            title: refinedTitle,
            lastModelId: modelSnapshot.id,
            updatedAtLabel: 'Just now',
            messages: [...t.messages, botMsg],
          };
        })
      );
      setIsLoading(false);

      if (togglesSnapshot.voiceAutoSpeak) {
        setSpeakingMsgId(botId);
        scheduleTimer(() => setSpeakingMsgId((cur) => (cur === botId ? null : cur)), 2400);
      }
    }, simDelayMs);
  };

  const renderGatingBanner = () => {
    if (!isCurrentAgentGated || !currentAgentObj) return null;
    return (
      <div className={`mb-4 rounded-2xl p-4 border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${theme.gatingBanner}`}>
        <div className="flex items-start gap-3">
          <div
            className={`p-2 rounded-xl shrink-0 ${
              theme.isDark ? 'bg-amber-500/20 text-amber-300' : 'bg-amber-100 text-amber-700'
            }`}
          >
            <Lock className="w-4 h-4" />
          </div>
          <div>
            <p className="text-sm font-semibold">
              Agent {currentAgentObj.number} ({currentAgentObj.name}) is Gated for Public Visitors
            </p>
            <p className={`text-xs mt-0.5 ${theme.isDark ? 'text-amber-200/80' : 'text-amber-800/80'}`}>
              Sign in with Google to merge your guest history & unlock real OAuth tools, or test safely with Demo Sandbox.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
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
            type="button"
            onClick={handleSignInWithGoogle}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer ${theme.sendBtn}`}
          >
            Sign in with Google
          </button>
        </div>
      </div>
    );
  };

  const renderGuardrailBanner = () => {
    if (!isLocalOfflineBlocked && !compatibilityIssue) return null;

    const fallbackModelId =
      currentAgentObj?.requiresVision || pendingFoodPhoto
        ? 'gemini-2.5-flash'
        : currentAgentObj?.requiresTools
        ? localRuntimeStatus === 'online'
          ? 'ollama/qwen2.5:14b'
          : 'gemini-2.5-flash'
        : 'gemini-2.5-flash';

    const fallbackModel = MODEL_CATALOG.find((m) => m.id === fallbackModelId) ?? MODEL_CATALOG[0];

    return (
      <div
        className={`mb-2 rounded-2xl px-3.5 py-2.5 border flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs ${
          theme.isDark
            ? 'bg-amber-500/10 border-amber-500/30 text-amber-100'
            : 'bg-amber-50 border-amber-200 text-amber-950'
        }`}
      >
        <div className="flex items-center gap-2">
          {isLocalOfflineBlocked ? (
            <WifiOff className="w-4 h-4 text-rose-500 shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
          )}
          <span>
            {isLocalOfflineBlocked ? (
              <>
                <strong>{activeModel.label}</strong> is unreachable because your Local runtime is offline.
              </>
            ) : (
              <>
                <strong>{activeModel.label}</strong> mismatch: <strong>{compatibilityIssue}</strong>.
              </>
            )}
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {isLocalOfflineBlocked && (
            <button
              type="button"
              onClick={handleProbeLocalRuntime}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-medium cursor-pointer ${theme.pillIdle}`}
            >
              Retry Local Probe
            </button>
          )}
          <button
            type="button"
            onClick={() => handleSelectModel(fallbackModel.id)}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer ${theme.sendBtn}`}
          >
            Switch to {fallbackModel.label}
          </button>
        </div>
      </div>
    );
  };

  const sidebarContent = (
    <SidebarThreadList
      theme={theme}
      threads={ownerThreads}
      activeThreadId={activeThread?.id ?? ''}
      authMode={authMode}
      freeRemaining={freeRemaining}
      sandboxUnlocked={sandboxUnlocked}
      visitorId={VISITOR_ID}
      oauthUserId={OAUTH_USER_ID}
      onSelectThread={handleSelectThread}
      onNewChat={() => handleNewChat()}
      onTogglePin={handleTogglePin}
      onRenameThread={handleRenameThread}
      onDeleteThread={handleDeleteThread}
      onSwitchAuthMode={handleToggleAuthMode}
    />
  );

  const ActiveIcon = currentAgentObj?.icon || Sparkles;
  const totalMessages = ownerThreads.reduce((acc, t) => acc + t.messages.length, 0);

  return (
    <div className={`h-screen w-full flex flex-col overflow-hidden transition-colors duration-200 ${theme.rootBg}`}>
      {toastNotice && (
        <div
          className={`fixed top-4 left-1/2 -translate-x-1/2 z-50 px-3.5 py-2 rounded-full text-xs font-medium shadow-xl border flex items-center gap-2 ${
            theme.isDark
              ? 'bg-[#171717]/95 text-white border-white/15'
              : 'bg-[#1C1917] text-[#FAF9F6] border-[#44403C]'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
          <span>{toastNotice}</span>
        </div>
      )}

      <div className="flex-1 min-h-0 flex overflow-hidden">
        {/* Left Sidebar: Per-User Thread History */}
        <aside className={`hidden lg:block w-72 shrink-0 ${theme.sidebarBg}`}>{sidebarContent}</aside>
        {mobileSidebarOpen && (
          <div className="fixed inset-0 z-40 lg:hidden flex">
            <div className={`w-72 max-w-[84vw] ${theme.sidebarBg}`}>{sidebarContent}</div>
            <div className="flex-1 bg-black/45" onClick={() => setMobileSidebarOpen(false)} />
          </div>
        )}

        {/* Center Main Stage */}
        <div className="flex-1 min-w-0 flex flex-col overflow-hidden">
          <header className={`px-3 sm:px-5 py-2 flex items-center justify-between gap-2 shrink-0 ${theme.headerBg}`}>
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                onClick={() => setMobileSidebarOpen(true)}
                className={`lg:hidden p-2 rounded-xl cursor-pointer ${theme.pillIdle}`}
                aria-label="Open conversations sidebar"
              >
                <Menu className="w-4 h-4" />
              </button>

              {/* Top-Left ChatGPT-Style Cloud/Local Model Picker */}
              <ModelPickerDropdown
                theme={theme}
                models={MODEL_CATALOG}
                activeModel={activeModel}
                activeAgentObj={currentAgentObj}
                hasPendingFoodPhoto={pendingFoodPhoto}
                localRuntimeStatus={localRuntimeStatus}
                onSelectModel={handleSelectModel}
                onProbeLocalRuntime={handleProbeLocalRuntime}
                onToggleLocalOffline={handleToggleLocalOffline}
              />

              {activeThread && (
                <span
                  className={`hidden xl:inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg border truncate max-w-[220px] ${
                    theme.isDark ? 'border-white/10 text-neutral-300 bg-white/5' : 'border-[#E7E5E4] text-[#44403C] bg-[#F3F1EC]'
                  }`}
                  title={activeThread.title}
                >
                  <ActiveIcon className="w-3.5 h-3.5 shrink-0 opacity-75" />
                  <span className="truncate">{activeThread.title}</span>
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
              {/* Dark (Slate) / Light (Editorial) Theme Toggle */}
              <button
                type="button"
                onClick={() => setThemeMode((m) => (m === 'dark' ? 'light' : 'dark'))}
                title={themeMode === 'dark' ? 'Switch to Light (Editorial)' : 'Switch to Dark (Slate)'}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-[11px] font-medium transition cursor-pointer ${theme.pillIdle}`}
              >
                {themeMode === 'dark' ? (
                  <>
                    <Sun className="w-3.5 h-3.5 text-amber-300" />
                    <span className="hidden sm:inline">Slate · Dark</span>
                  </>
                ) : (
                  <>
                    <Moon className="w-3.5 h-3.5 text-[#1C1917]" />
                    <span className="hidden sm:inline">Editorial · Light</span>
                  </>
                )}
              </button>

              {/* Auth Tier Switcher */}
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={handleToggleAuthMode}
                  title="Toggle Hybrid Visitor Identity (Guest Cookie ↔ Google OAuth Merge)"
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
                      <span className="hidden sm:inline">Google OAuth</span>
                      <span className="sm:hidden">OAuth</span>
                    </>
                  ) : (
                    <>
                      <Shield className="w-3 h-3" />
                      <span className="hidden sm:inline">Guest ({freeRemaining}/{GUEST_TURN_LIMIT} free)</span>
                      <span className="sm:hidden">{freeRemaining}/{GUEST_TURN_LIMIT}</span>
                    </>
                  )}
                </button>

                {authMode === 'public' && freeRemaining === 0 && (
                  <button
                    type="button"
                    onClick={() => setFreeRemaining(GUEST_TURN_LIMIT)}
                    title="Reset 24h Guest Sandbox demo turns"
                    className={`px-2 py-1.5 rounded-full text-[10px] font-medium cursor-pointer ${theme.pillIdle}`}
                  >
                    Reset
                  </button>
                )}
              </div>

              {import.meta.env.DEV && (
                <button
                  type="button"
                  onClick={() => setStateInspectorOpen(true)}
                  title="Inspect UI State & Django DRF /api/chat + /api/models Contract"
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-medium transition cursor-pointer ${theme.pillIdle}`}
                >
                  <Eye className="w-3.5 h-3.5" />
                  <span className="hidden xl:inline">Inspect API</span>
                </button>
              )}

              <button
                type="button"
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

          {/* Chat Thread */}
          <main className="flex-1 overflow-y-auto px-3 sm:px-5 py-4 sm:py-6">
            <div className="mx-auto max-w-3xl space-y-5">
              {renderGatingBanner()}

              {!activeThread ? (
                <div className={`rounded-2xl p-8 text-center border ${theme.cardSurface}`}>
                  <Sparkles className={`w-6 h-6 mx-auto mb-2 ${theme.accentText}`} />
                  <h2 className={`text-base ${theme.headingFont}`}>No Active Conversation</h2>
                  <p className={`text-xs mt-1 mb-4 ${theme.mutedText}`}>
                    Create a new thread in your history sidebar to start testing Cloud & Local models.
                  </p>
                  <button
                    type="button"
                    onClick={() => handleNewChat('weather')}
                    className={`px-4 py-2 rounded-full text-xs font-semibold cursor-pointer ${theme.sendBtn}`}
                  >
                    + New Conversation
                  </button>
                </div>
              ) : (
                currentMessages.map((msg) => {
                  const isUser = msg.role === 'user';
                  const msgModel = msg.modelProfileId
                    ? MODEL_CATALOG.find((m) => m.id === msg.modelProfileId)
                    : null;
                  const msgAgent = msg.agentId
                    ? SPECIALIZED_AGENTS.find((a) => a.id === msg.agentId)
                    : currentAgentObj;
                  const MsgAgentIcon = msgAgent?.icon || Sparkles;

                  return (
                    <div key={msg.id} className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
                      <div className={`${isUser ? 'max-w-[85%] sm:max-w-[75%]' : 'w-full max-w-[95%] sm:max-w-[88%]'}`}>
                        <div className={`flex items-start gap-3 ${isUser ? 'justify-end' : ''}`}>
                          {!isUser && (
                            <div className={`w-7 h-7 rounded-full shrink-0 flex items-center justify-center mt-0.5 ${theme.avatarBg}`}>
                              <MsgAgentIcon className="w-3.5 h-3.5" />
                            </div>
                          )}

                          <div className={`min-w-0 ${isUser ? theme.userBubble : `${theme.botBubble} flex-1`}`}>
                            {!isUser && (msgModel || msg.meta?.badge) && (
                              <div className="flex flex-wrap items-center gap-1.5 mb-1.5">
                                {msgModel && (
                                  <span
                                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium ${
                                      msgModel.tier === 'cloud'
                                        ? theme.isDark
                                          ? 'bg-sky-500/15 text-sky-300'
                                          : 'bg-sky-50 text-sky-800 border border-sky-200/80'
                                        : theme.isDark
                                        ? 'bg-amber-500/15 text-amber-300'
                                        : 'bg-amber-50 text-amber-800 border border-amber-200/80'
                                    }`}
                                  >
                                    {msgModel.tier === 'cloud' ? (
                                      <Cloud className="w-2.5 h-2.5" />
                                    ) : (
                                      <Cpu className="w-2.5 h-2.5" />
                                    )}
                                    <span>{msgModel.label}</span>
                                    <span className="opacity-70">
                                      · {msgModel.tier === 'cloud' ? 'Cloud' : `${msgModel.provider} Local`}
                                    </span>
                                  </span>
                                )}
                                {msg.latencyMs && (
                                  <span className={`text-[10px] font-mono ${theme.mutedText}`}>
                                    {(msg.latencyMs / 1000).toFixed(1)}s
                                  </span>
                                )}
                                {msg.meta?.badge && (
                                  <span className={`text-[10px] font-medium ${theme.mutedText}`}>
                                    · {msg.meta.badge}
                                  </span>
                                )}
                              </div>
                            )}

                            <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                            <MessageCards
                              msg={msg}
                              theme={theme}
                              speakingMsgId={speakingMsgId}
                              onToggleSpeak={(id) => setSpeakingMsgId((cur) => (cur === id ? null : id))}
                              onOpenPanel={(tab) => {
                                setRightPanelTab(tab);
                                setRightPanelOpen(true);
                              }}
                            />
                          </div>
                        </div>

                        <div
                          className={`text-[10px] mt-1 px-1 ${theme.mutedText} ${isUser ? 'text-right' : 'pl-10'}`}
                        >
                          {msg.timestamp}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}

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

          {/* Composer Bar */}
          <div className="w-full mx-auto max-w-3xl px-3 sm:px-5 pb-4 pt-1">
            {renderGuardrailBanner()}

            {currentAgentObj && activeThread && (
              <div className="flex items-center gap-1.5 overflow-x-auto pb-2">
                {currentAgentObj.samplePrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => handleSendMessage(prompt)}
                    className={`shrink-0 text-[11px] px-2.5 py-1 rounded-full transition cursor-pointer ${theme.pillIdle}`}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            <div className={`relative p-2.5 sm:p-3 transition-all ${theme.composerWrap}`}>
              {plusMenuOpen && (
                <div
                  ref={plusMenuRef}
                  className={`absolute bottom-full left-0 mb-2.5 z-30 w-[min(92vw,340px)] rounded-2xl p-3 shadow-2xl border ${theme.popoverBg}`}
                >
                  <div className={`flex items-center justify-between px-1 pb-2 mb-2 border-b ${theme.divider}`}>
                    <span className="text-[11px] font-semibold uppercase tracking-wider opacity-70">
                      {hasSentTurn ? 'New Agent Thread or Attach' : 'Bind Agent Mode or Attach'}
                    </span>
                    <button
                      type="button"
                      onClick={() => setPlusMenuOpen(false)}
                      className="p-1 rounded-md opacity-60 hover:opacity-100 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>

                  <div className="space-y-1">
                    {SPECIALIZED_AGENTS.map((agent) => {
                      const Icon = agent.icon;
                      const active = activeAgent === agent.id;
                      const locked = agent.access === 'gated' && authMode === 'public' && !sandboxUnlocked;

                      return (
                        <button
                          key={agent.id}
                          type="button"
                          onClick={() => handleSelectAgentMode(agent.id)}
                          className={`w-full text-left flex items-start gap-2.5 p-2 rounded-xl transition cursor-pointer ${
                            active
                              ? theme.isDark
                                ? 'bg-white/15 text-white'
                                : 'bg-[#1C1917] text-[#FAF9F6]'
                              : theme.isDark
                              ? 'hover:bg-white/10'
                              : 'hover:bg-[#F3F1EC]'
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

                  <div className={`mt-2.5 pt-2 border-t ${theme.divider} grid grid-cols-2 gap-1.5`}>
                    <button
                      type="button"
                      onClick={handleAttachFoodPhoto}
                      className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-xl text-[11px] font-medium cursor-pointer ${
                        theme.isDark
                          ? 'bg-orange-500/15 text-orange-300 hover:bg-orange-500/25'
                          : 'bg-orange-50 text-orange-800 hover:bg-orange-100'
                      }`}
                    >
                      <Camera className="w-3.5 h-3.5" /> Attach Food Photo
                    </button>
                    <button
                      type="button"
                      onClick={handleUploadMockPdf}
                      className={`flex items-center justify-center gap-1.5 px-2.5 py-2 rounded-xl text-[11px] font-medium cursor-pointer ${
                        theme.isDark
                          ? 'bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25'
                          : 'bg-emerald-50 text-emerald-800 hover:bg-emerald-100'
                      }`}
                    >
                      <Upload className="w-3.5 h-3.5" /> Upload RAG PDF
                    </button>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-1.5 mb-2">
                {currentAgentObj && (
                  <span
                    className={`inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full text-xs font-medium ${
                      theme.isDark ? 'bg-white/10 text-white' : 'bg-[#1C1917] text-[#FAF9F6]'
                    }`}
                  >
                    <ActiveIcon className="w-3.5 h-3.5" />
                    <span>
                      {currentAgentObj.number} {currentAgentObj.name}
                    </span>
                    {!hasSentTurn ? (
                      <button
                        type="button"
                        onClick={() => handleSelectAgentMode('general')}
                        title="Remove agent pill before Turn 1 (return to General Hub)"
                        className="p-0.5 rounded-full hover:bg-black/20 cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    ) : (
                      <span
                        title="Specialized Agent is permanently bound to this thread (Ticket 02)"
                        className="pl-0.5 pr-1 opacity-70"
                      >
                        <Lock className="w-2.5 h-2.5" />
                      </span>
                    )}
                  </span>
                )}

                {activeAgent === 'weather' && (
                  <button
                    type="button"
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

                {pendingFoodPhoto && (
                  <span
                    className={`inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full text-[11px] font-medium ${
                      theme.isDark ? 'bg-orange-500/20 text-orange-200' : 'bg-orange-100 text-orange-800'
                    }`}
                  >
                    <Camera className="w-3 h-3" /> meal_photo.jpg
                    <button type="button" onClick={() => setPendingFoodPhoto(false)} className="p-0.5 cursor-pointer">
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                )}

                {isRecording && (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-rose-500 text-white animate-pulse">
                    <Radio className="w-3 h-3" /> Recording audio (1.5s)...
                  </span>
                )}
              </div>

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
                  isCurrentAgentGated && currentAgentObj
                    ? `Unlock ${currentAgentObj.name} via Google Sign-In or Demo Sandbox above...`
                    : currentAgentObj
                    ? `Ask ${currentAgentObj.name} (${activeModel.label})...`
                    : `Message any of the 9 agents via ${activeModel.label}...`
                }
                className={`w-full resize-none bg-transparent text-sm px-1 py-1 focus:outline-none max-h-28 ${theme.inputText}`}
              />

              <div className={`flex items-center justify-between gap-2 mt-2 pt-1.5 border-t ${theme.divider}`}>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setPlusMenuOpen((o) => !o)}
                    title="Switch Agent Mode or Attach Files (+)"
                    className={`w-8 h-8 rounded-full flex items-center justify-center transition cursor-pointer ${
                      plusMenuOpen ? theme.pillActive : theme.pillIdle
                    }`}
                  >
                    <Plus className={`w-4 h-4 transition-transform ${plusMenuOpen ? 'rotate-45' : ''}`} />
                  </button>

                  <button
                    type="button"
                    onClick={() => setToggles((t) => ({ ...t, webSearch: !t.webSearch }))}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                      toggles.webSearch ? 'bg-sky-500 text-white' : theme.pillIdle
                    }`}
                  >
                    <Globe className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Search</span>
                  </button>

                  <button
                    type="button"
                    onClick={toggleRag}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                      toggles.rag ? 'bg-emerald-600 text-white' : theme.pillIdle
                    }`}
                  >
                    <FileText className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">RAG</span>
                    <span className="text-[10px] opacity-80">({ragDocs.filter((d) => d.active).length})</span>
                  </button>

                  {toggles.rag && (
                    <button
                      type="button"
                      onClick={() => {
                        setRightPanelTab('rag');
                        setRightPanelOpen(true);
                      }}
                      className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-full text-[11px] font-medium cursor-pointer ${theme.pillIdle}`}
                    >
                      Docs
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => setToggles((t) => ({ ...t, voiceAutoSpeak: !t.voiceAutoSpeak }))}
                    title="Toggle optional spoken playback on replies"
                    className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                      toggles.voiceAutoSpeak ? 'bg-violet-600 text-white' : theme.pillIdle
                    }`}
                  >
                    {toggles.voiceAutoSpeak ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                    <span className="hidden md:inline">Speak</span>
                  </button>
                </div>

                <div className="relative flex items-center gap-1.5 shrink-0">
                  {isVoiceSheetOpen && (
                    <div
                      className={`absolute bottom-11 right-0 w-72 rounded-2xl border p-3.5 shadow-2xl z-30 backdrop-blur-md ${
                        theme.isDark
                          ? 'bg-[#121622]/95 border-white/15 text-slate-100'
                          : 'bg-white/95 border-[#E7E5E4] text-stone-900'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-2.5">
                        <div className="flex items-center gap-2">
                          <span
                            className={`w-2 h-2 rounded-full ${
                              isRecording ? 'bg-rose-500 animate-ping' : 'bg-violet-500'
                            }`}
                          />
                          <span className="text-xs font-semibold">
                            {isRecording ? 'Listening…' : 'AI Voice · Live Sample'}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setIsVoiceSheetOpen(false)}
                          className={`p-1 rounded-lg cursor-pointer ${theme.mutedText} hover:opacity-100`}
                          aria-label="Close voice panel"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      {/* Animated Gemini-style Waveform */}
                      <div
                        className={`h-12 rounded-xl flex items-center justify-center gap-1 mb-3 px-3 ${
                          theme.isDark ? 'bg-white/5' : 'bg-stone-100'
                        }`}
                      >
                        {[18, 30, 42, 24, 38, 46, 28, 34, 20, 40, 26, 16].map((h, idx) => (
                          <span
                            key={idx}
                            style={{ height: `${isRecording ? h : Math.max(10, Math.round(h * 0.45))}px` }}
                            className={`w-1 rounded-full transition-all duration-300 ${
                              isRecording
                                ? 'bg-gradient-to-t from-violet-500 to-sky-400 animate-pulse'
                                : theme.isDark
                                ? 'bg-violet-400/50'
                                : 'bg-violet-500/60'
                            }`}
                          />
                        ))}
                      </div>

                      {/* Quick Voice Samples */}
                      <p className={`text-[10px] font-semibold uppercase tracking-wider mb-1.5 ${theme.mutedText}`}>
                        Sample Voice Prompts
                      </p>
                      <div className="flex flex-wrap gap-1.5 mb-3">
                        {[
                          currentAgentObj?.voiceTranscript || 'Summarize my last 3 updates',
                          'Check weather in Cairo today',
                          'Explain this in 2 bullets',
                        ].map((sample) => (
                          <button
                            key={sample}
                            type="button"
                            onClick={() => {
                              setInputText(sample);
                              setIsVoiceSheetOpen(false);
                              triggerToast('Voice sample loaded into composer');
                            }}
                            className={`text-[11px] px-2 py-1 rounded-lg border text-left transition cursor-pointer truncate max-w-full ${
                              theme.isDark
                                ? 'border-white/10 bg-white/5 hover:bg-white/10 text-slate-200'
                                : 'border-stone-200 bg-stone-50 hover:bg-stone-100 text-stone-700'
                            }`}
                          >
                            “{sample}”
                          </button>
                        ))}
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={handleMicClick}
                          className={`flex-1 h-8 rounded-full text-xs font-semibold flex items-center justify-center gap-1.5 transition cursor-pointer ${
                            isRecording
                              ? 'bg-rose-500 text-white animate-pulse'
                              : 'bg-gradient-to-r from-violet-600 to-sky-500 text-white hover:opacity-95'
                          }`}
                        >
                          <Mic className="w-3.5 h-3.5" />
                          {isRecording ? 'Recording…' : 'Start Listening'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setToggles((t) => ({ ...t, voiceAutoSpeak: !t.voiceAutoSpeak }))}
                          className={`h-8 px-2.5 rounded-full text-[11px] font-medium border transition cursor-pointer ${
                            toggles.voiceAutoSpeak
                              ? 'bg-violet-600/20 border-violet-500/40 text-violet-300'
                              : theme.pillIdle
                          }`}
                        >
                          {toggles.voiceAutoSpeak ? 'Auto-Speak ON' : 'Auto-Speak'}
                        </button>
                      </div>
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={handleMicClick}
                    title="Agent 06: Turn-based Voice Input (simulates 1.5s recording)"
                    className={`w-8 h-8 rounded-full flex items-center justify-center transition cursor-pointer ${
                      isRecording ? 'bg-rose-500 text-white ring-4 ring-rose-500/30 animate-pulse' : theme.pillIdle
                    }`}
                  >
                    <Mic className="w-4 h-4" />
                  </button>

                  <button
                    type="button"
                    onClick={() => setIsVoiceSheetOpen((prev) => !prev)}
                    title="Open Gemini-style Live Voice & Sample view"
                    className={`h-8 px-2.5 rounded-full flex items-center gap-1.5 text-xs font-medium transition cursor-pointer ${
                      isVoiceSheetOpen || isRecording
                        ? 'bg-gradient-to-r from-violet-600 to-sky-500 text-white shadow-md'
                        : theme.pillIdle
                    }`}
                  >
                    <AudioLines className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Live</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => handleSendMessage()}
                    disabled={
                      !inputText.trim() ||
                      isLoading ||
                      !activeThread ||
                      Boolean(compatibilityIssue) ||
                      isLocalOfflineBlocked ||
                      isCurrentAgentGated ||
                      isGuestQuotaExhausted
                    }
                    title={
                      isLocalOfflineBlocked
                        ? 'Disabled: Local runtime is offline'
                        : compatibilityIssue
                        ? `Disabled: ${compatibilityIssue}`
                        : isCurrentAgentGated
                        ? 'Disabled: Sign in with Google or unlock Demo Sandbox'
                        : isGuestQuotaExhausted
                        ? 'Disabled: 429 RATE_LIMITED (15 turns / 24h Guest cap)'
                        : 'Send to Django DRF POST /api/chat'
                    }
                    className={`h-8 px-3 rounded-full flex items-center gap-1.5 text-xs font-semibold transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${theme.sendBtn}`}
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span className="hidden sm:inline">Send</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <WorkspacePanel
          open={rightPanelOpen}
          theme={theme}
          activeTab={rightPanelTab}
          onSelectTab={setRightPanelTab}
          onClose={() => setRightPanelOpen(false)}
          sheetRows={sheetRows}
          onSheetCellChange={handleSheetCellChange}
          onAddSheetRow={handleAddSheetRow}
          authMode={authMode}
          sandboxUnlocked={sandboxUnlocked}
          ragDocs={ragDocs}
          onToggleRagDoc={(docId) =>
            setRagDocs((prev) => prev.map((d) => (d.id === docId ? { ...d, active: !d.active } : d)))
          }
          onUploadMockPdf={handleUploadMockPdf}
          ragEnabled={toggles.rag}
          onToggleRagEnabled={() => setToggles((t) => ({ ...t, rag: !t.rag }))}
          providers={providers}
          onChangeVectorStore={(vs) => setProviders((p) => ({ ...p, vectorStore: vs }))}
          codeTab={codeTab}
          onSelectCodeTab={setCodeTab}
          copiedCode={copiedCode}
          onCopyCode={handleCopyCode}
        />
      </div>

      <StateInspectorModal
        open={stateInspectorOpen}
        onClose={() => setStateInspectorOpen(false)}
        theme={theme}
        themeMode={themeMode}
        activeAgent={activeAgent}
        activeThreadId={activeThread?.id ?? ''}
        activeThreadTitle={activeThread?.title ?? ''}
        localRuntimeStatus={localRuntimeStatus}
        mergedGuestCount={mergedGuestCount}
        toggles={toggles}
        authMode={authMode}
        freeRemaining={freeRemaining}
        sandboxUnlocked={sandboxUnlocked}
        rightPanelOpen={rightPanelOpen}
        rightPanelTab={rightPanelTab}
        threadCount={ownerThreads.length}
        totalMessages={totalMessages}
        currentThreadMessages={currentMessages.length}
        liveBackendPayload={liveBackendPayload}
        providers={providers}
        onChangeProviders={setProviders}
      />
    </div>
  );
}
