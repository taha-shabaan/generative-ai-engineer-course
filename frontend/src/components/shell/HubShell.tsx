import { useEffect, useRef, useState } from 'react';
import {
  ArrowUp,
  AudioLines,
  Camera,
  FileText,
  Globe,
  Lock,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  ShieldCheck,
  Sun,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import {
  buildSupabaseGoogleOAuthUrl,
  extractOAuthAccessTokenFromHash,
  fetchAuthMe,
  logoutUser,
  signInWithGoogleToken,
} from '../../api/auth';
import { streamChatTurn } from '../../api/chat';
import { ApiError } from '../../api/client';
import { fetchModels, refreshLocalModels } from '../../api/models';
import { fetchSheetsWorkspace, saveSheetsWorkspace } from '../../api/sheets';
import { deleteThread, fetchThreads, updateThread } from '../../api/threads';
import { transcribeVoiceAudio, uploadAttachment, uploadRagDocument } from '../../api/uploads';
import { getAgentMeta, SPECIALIZED_AGENTS } from '../../config/agents';
import { envConfig } from '../../config/env';
import { getHubTheme } from '../../styles/themes';
import type { ModelsCatalog, TurnDto, UploadResponseDto } from '../../types/api';
import type {
  AgentId,
  Artifact,
  ChatMessage,
  ComposerToggles,
  LocalRuntimeStatus,
  ModelProfile,
  RagDoc,
  RightPanelTab,
  SheetRow,
  ThemeMode,
  ThreadRecord,
  VisitorIdentity,
} from '../../types/domain';
import { ChatMessageList } from '../chat/ChatMessageList';
import { LiveVoiceCard } from '../chat/LiveVoiceCard';
import { GuardrailBanner, getCompatibilityIssue } from '../models/GuardrailBanner';
import { ModelPickerDropdown } from '../models/ModelPickerDropdown';
import { SidebarThreadList } from '../sidebar/SidebarThreadList';
import { RightWorkspacePanel } from '../workspace/RightWorkspacePanel';

const THEME_STORAGE_KEY = 'hub_theme_mode';

function readInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') {
    return 'dark';
  }
  const param = new URLSearchParams(window.location.search).get('theme')?.toLowerCase();
  if (param === 'editorial' || param === 'light') {
    return 'light';
  }
  if (param === 'slate' || param === 'dark') {
    return 'dark';
  }
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
  return stored === 'light' || stored === 'dark' ? stored : 'dark';
}

export function HubShell() {
  const [themeMode, setThemeMode] = useState<ThemeMode>(readInitialTheme);
  const [identity, setIdentity] = useState<VisitorIdentity | null>(null);
  const [identityError, setIdentityError] = useState<string | null>(null);
  const [modelsCatalog, setModelsCatalog] = useState<ModelsCatalog>({
    cloud: [],
    local: [],
    localRuntime: { status: 'offline' },
  });
  const [selectedModelId, setSelectedModelId] = useState<string>('');
  const [isProbingLocal, setIsProbingLocal] = useState(false);
  const [threads, setThreads] = useState<ThreadRecord[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [activeAgentId, setActiveAgentId] = useState<AgentId>('general');
  const [searchQuery, setSearchQuery] = useState('');
  const [threadActionError, setThreadActionError] = useState<string | null>(null);
  const [isAgentMenuOpen, setIsAgentMenuOpen] = useState(false);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isRightPanelOpen, setIsRightPanelOpen] = useState(false);
  const [activePanelTab, setActivePanelTab] = useState<RightPanelTab>('sheets');
  const [draftPrompt, setDraftPrompt] = useState('');
  const [toggles, setToggles] = useState<ComposerToggles>({
    webSearch: false,
    rag: false,
    voiceAutoSpeak: false,
  });
  const [isVoiceSheetOpen, setIsVoiceSheetOpen] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [geoLocation, setGeoLocation] = useState<{ latitude: number; longitude: number } | null>(
    null,
  );
  const [pendingAttachments, setPendingAttachments] = useState<UploadResponseDto[]>([]);
  const [isUploadingImage, setIsUploadingImage] = useState(false);
  const [multimodalNotice, setMultimodalNotice] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isAuthBusy, setIsAuthBusy] = useState(false);
  const [sheetName, setSheetName] = useState('Q4_AI_Hub_Tracker');
  const [sheetMode, setSheetMode] = useState<'oauth' | 'sandbox'>('sandbox');
  const [sheetRows, setSheetRows] = useState<SheetRow[]>([]);
  const [isSavingSheet, setIsSavingSheet] = useState(false);
  const [sheetSaveStatus, setSheetSaveStatus] = useState<'idle' | 'saved' | 'error'>('idle');
  const sheetRowsRef = useRef<SheetRow[]>([]);
  const [ragDocs, setRagDocs] = useState<RagDoc[]>([]);
  const [isUploadingRag, setIsUploadingRag] = useState(false);
  const [ragUploadError, setRagUploadError] = useState<string | null>(null);
  const searchMountedRef = useRef(false);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const openSidebarBtnRef = useRef<HTMLButtonElement | null>(null);
  const closeSidebarBtnRef = useRef<HTMLButtonElement | null>(null);
  const sidebarRef = useRef<HTMLElement | null>(null);
  const openWorkspaceBtnRef = useRef<HTMLButtonElement | null>(null);
  const agentTriggerBtnRef = useRef<HTMLButtonElement | null>(null);
  const liveVoiceTriggerBtnRef = useRef<HTMLButtonElement | null>(null);

  const theme = getHubTheme(themeMode);
  const activeThread = threads.find((thread) => thread.id === activeThreadId) ?? null;
  const isAgentLocked = Boolean(activeThread && activeThread.messages.length > 0);
  const currentAgent = getAgentMeta(activeThread ? activeThread.agentId : activeAgentId);

  useEffect(() => {
    window.localStorage.setItem(THEME_STORAGE_KEY, themeMode);
    document.documentElement.dataset.theme = themeMode;
  }, [themeMode]);

  useEffect(() => {
    if (!isAgentMenuOpen && !isVoiceSheetOpen && !isSidebarOpen && !isRightPanelOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') {
        return;
      }

      if (isAgentMenuOpen) {
        setIsAgentMenuOpen(false);
        agentTriggerBtnRef.current?.focus();
        return;
      }

      if (isVoiceSheetOpen) {
        setIsListening(false);
        setIsVoiceSheetOpen(false);
        liveVoiceTriggerBtnRef.current?.focus();
        return;
      }

      if (isSidebarOpen) {
        setIsSidebarOpen(false);
        openSidebarBtnRef.current?.focus();
        return;
      }

      if (isRightPanelOpen) {
        setIsRightPanelOpen(false);
        openWorkspaceBtnRef.current?.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isAgentMenuOpen, isVoiceSheetOpen, isSidebarOpen, isRightPanelOpen]);

  useEffect(() => {
    if (!isSidebarOpen) {
      return;
    }

    const sidebar = sidebarRef.current;
    if (!sidebar) {
      return;
    }

    const getFocusables = () =>
      Array.from(
        sidebar.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
        ),
      );

    if (closeSidebarBtnRef.current) {
      closeSidebarBtnRef.current.focus();
    } else {
      getFocusables()[0]?.focus();
    }

    const handleTabTrap = (event: KeyboardEvent) => {
      if (event.key !== 'Tab') {
        return;
      }
      const focusables = getFocusables();
      if (focusables.length === 0) {
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement as HTMLElement | null;

      if (!event.shiftKey && (active === last || !sidebar.contains(active))) {
        event.preventDefault();
        first.focus();
      } else if (event.shiftKey && (active === first || !sidebar.contains(active))) {
        event.preventDefault();
        last.focus();
      }
    };

    document.addEventListener('keydown', handleTabTrap);
    return () => document.removeEventListener('keydown', handleTabTrap);
  }, [isSidebarOpen]);

  useEffect(() => {
    let cancelled = false;

    fetchModels()
      .then((catalog) => {
        if (!cancelled) {
          setModelsCatalog(catalog);
          setSelectedModelId((prev) => {
            if (prev) return prev;
            const firstAvailableCloud = catalog.cloud.find((m) => m.available);
            return firstAvailableCloud?.id || catalog.cloud[0]?.id || catalog.local[0]?.id || '';
          });
        }
      })
      .catch(() => {
        // Keep empty catalog if /api/models is temporarily unreachable
      });

    const bootstrapSession = async () => {
      const oauthToken = extractOAuthAccessTokenFromHash(window.location.hash);
      if (oauthToken) {
        window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`);
        try {
          await signInWithGoogleToken(oauthToken);
        } catch (err) {
          if (!cancelled) {
            setIdentityError(err instanceof Error ? err.message : 'Google OAuth sign-in failed');
          }
        }
      }

      fetchAuthMe()
        .then((data) => {
          if (!cancelled) {
            setIdentity(data);
            setIdentityError(null);
          }
        })
        .catch((err) => {
          if (!cancelled) {
            setIdentityError(err instanceof Error ? err.message : 'Unable to load visitor identity');
          }
        });

      fetchThreads()
        .then((items) => {
          if (!cancelled) {
            setThreads(items);
          }
        })
        .catch(() => {
          // Non-blocking on initial shell mount if thread endpoint is unavailable
        });

      fetchSheetsWorkspace()
        .then((sheet) => {
          if (!cancelled) {
            setSheetName(sheet.sheet_name);
            setSheetMode(sheet.mode);
            sheetRowsRef.current = sheet.rows;
            setSheetRows(sheet.rows);
          }
        })
        .catch(() => {
          // Non-blocking on initial shell mount if sheets endpoint is unavailable
        });
    };

    void bootstrapSession();

    return () => {
      cancelled = true;
    };
  }, []);

  const handleProbeLocalRuntime = async () => {
    setIsProbingLocal(true);
    try {
      const catalog = await refreshLocalModels();
      setModelsCatalog(catalog);
    } finally {
      setIsProbingLocal(false);
    }
  };

  const allModels: ModelProfile[] = [...modelsCatalog.cloud, ...modelsCatalog.local];
  const activeModel = allModels.find((m) => m.id === selectedModelId) ?? null;
  const localRuntimeStatus: LocalRuntimeStatus = isProbingLocal
    ? 'probing'
    : modelsCatalog.localRuntime.status;
  const compatibilityIssue = getCompatibilityIssue({
    activeModel,
    allModels,
    localRuntimeStatus,
    agentName: currentAgent.name,
    requiresTools: currentAgent.requiresTools,
    requiresVision: currentAgent.requiresVision || pendingAttachments.length > 0,
  });

  useEffect(() => {
    if (!searchMountedRef.current) {
      searchMountedRef.current = true;
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      fetchThreads(searchQuery)
        .then((items) => {
          if (!cancelled) {
            setThreads(items);
            setThreadActionError(null);
          }
        })
        .catch((err) => {
          if (!cancelled) {
            setThreadActionError(err instanceof Error ? err.message : 'Unable to search threads');
          }
        });
    }, 150);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [searchQuery]);

  const toggleTheme = () => {
    setThemeMode((prev) => {
      const next: ThemeMode = prev === 'dark' ? 'light' : 'dark';
      if (typeof window !== 'undefined') {
        const url = new URL(window.location.href);
        url.searchParams.set('theme', next === 'light' ? 'editorial' : 'slate');
        window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
      }
      return next;
    });
  };

  const handleGoogleSignIn = () => {
    if (!envConfig.supabaseUrl) {
      setIdentityError('Configure VITE_SUPABASE_URL to enable Google OAuth.');
      return;
    }
    window.location.assign(buildSupabaseGoogleOAuthUrl(envConfig.supabaseUrl, window.location.href));
  };

  const handleSignOut = async () => {
    setIsAuthBusy(true);
    try {
      await logoutUser();
      const [nextIdentity, nextThreads] = await Promise.all([fetchAuthMe(), fetchThreads()]);
      setIdentity(nextIdentity);
      setThreads(nextThreads);
      setActiveThreadId(null);
      setIdentityError(null);
    } catch (err) {
      setIdentityError(err instanceof Error ? err.message : 'Unable to sign out');
    } finally {
      setIsAuthBusy(false);
    }
  };

  const handleSelectThread = (threadId: string) => {
    const selected = threads.find((thread) => thread.id === threadId);
    setActiveThreadId(threadId);
    if (selected) {
      setActiveAgentId(selected.agentId);
    }
    setIsSidebarOpen(false);
  };

  const handleNewChat = () => {
    setActiveThreadId(null);
    setActiveAgentId('general');
    setIsAgentMenuOpen(false);
    setIsSidebarOpen(false);
  };

  const handleSelectAgent = (agentId: AgentId) => {
    setIsAgentMenuOpen(false);
    if (isAgentLocked && activeThread && agentId !== activeThread.agentId) {
      // Immutable agent binding: switching agents on a started thread opens a new thread
      setActiveThreadId(null);
      setActiveAgentId(agentId);
      return;
    }
    setActiveAgentId(agentId);
  };

  const handleTogglePin = async (threadId: string) => {
    const target = threads.find((thread) => thread.id === threadId);
    if (!target) return;
    const nextPinned = !target.isPinned;
    const previous = threads;

    setThreadActionError(null);
    setThreads((prev) =>
      prev.map((thread) => (thread.id === threadId ? { ...thread, isPinned: nextPinned } : thread)),
    );

    try {
      const updated = await updateThread(threadId, { is_pinned: nextPinned });
      setThreads((prev) => prev.map((thread) => (thread.id === threadId ? updated : thread)));
    } catch (err) {
      setThreads(previous);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to update pin status');
    }
  };

  const handleRenameThread = async (threadId: string, newTitle: string) => {
    const previous = threads;
    setThreadActionError(null);
    setThreads((prev) =>
      prev.map((thread) =>
        thread.id === threadId ? { ...thread, title: newTitle, isTitleCustom: true } : thread,
      ),
    );

    try {
      const updated = await updateThread(threadId, { title: newTitle });
      setThreads((prev) => prev.map((thread) => (thread.id === threadId ? updated : thread)));
    } catch (err) {
      setThreads(previous);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to rename thread');
    }
  };

  const handleDeleteThread = async (threadId: string) => {
    const previous = threads;
    const previousActiveId = activeThreadId;
    setThreadActionError(null);
    setThreads((prev) => prev.filter((thread) => thread.id !== threadId));
    if (activeThreadId === threadId) {
      setActiveThreadId(null);
    }

    try {
      await deleteThread(threadId);
    } catch (err) {
      setThreads(previous);
      setActiveThreadId(previousActiveId);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to delete thread');
    }
  };

  const handleOpenPanelForTab = (tab: RightPanelTab) => {
    setActivePanelTab(tab);
    setIsRightPanelOpen(true);
  };

  const mapTurnDtoToMessage = (turn: TurnDto): ChatMessage => ({
    id: turn.id,
    role: turn.role,
    content: turn.content,
    timestamp: turn.created_at,
    modelId: turn.model_id,
    modelName: turn.model_name,
    modelTier: turn.model_tier,
    latencyMs: turn.latency_ms,
    agentId: turn.agent_id,
    artifacts: turn.artifacts,
  });

  const handleRequestGeolocation = () => {
    if (geoLocation) {
      setGeoLocation(null);
      setMultimodalNotice(null);
      return;
    }
    if (!navigator.geolocation?.getCurrentPosition) {
      setMultimodalNotice('Geolocation is not supported in this browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setGeoLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
        });
        setMultimodalNotice(null);
      },
      (err) => {
        setMultimodalNotice(err.message || 'Location permission denied.');
      },
    );
  };

  const handleImageFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) {
      return;
    }
    setIsUploadingImage(true);
    setMultimodalNotice(null);
    try {
      const uploaded = await uploadAttachment(file);
      setPendingAttachments((prev) => [...prev, uploaded]);
    } catch (err) {
      setMultimodalNotice(err instanceof Error ? err.message : 'Image upload failed.');
    } finally {
      setIsUploadingImage(false);
    }
  };

  const handleToggleListening = async () => {
    if (isListening) {
      if (mediaRecorderRef.current) {
        mediaRecorderRef.current.stop();
        mediaRecorderRef.current = null;
      }
      setIsListening(false);
      return;
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setIsListening(true);
      return;
    }

    setMultimodalNotice(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      audioChunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        for (const track of mediaStreamRef.current?.getTracks() ?? []) {
          track.stop();
        }
        mediaStreamRef.current = null;
        const audioBlob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        });
        audioChunksRef.current = [];
        if (audioBlob.size === 0) {
          return;
        }
        void transcribeVoiceAudio(audioBlob)
          .then((result) => {
            if (result.transcript) {
              setDraftPrompt(result.transcript);
            }
          })
          .catch((err) => {
            setMultimodalNotice(
              err instanceof Error ? err.message : 'Voice transcription failed.',
            );
          });
      };

      recorder.start();
      setIsListening(true);
    } catch (err) {
      setIsListening(false);
      setMultimodalNotice(err instanceof Error ? err.message : 'Microphone access denied.');
    }
  };

  const handleSendMessage = async () => {
    const trimmed = draftPrompt.trim();
    const attachmentIds = pendingAttachments.map((att) => att.id);
    const effectiveMessage = trimmed || (attachmentIds.length > 0 ? 'Analyze this meal photo' : '');
    if (!effectiveMessage || isStreaming || compatibilityIssue || !activeModel) {
      return;
    }

    const isNewThread = !activeThread;
    let currentThreadId = activeThread ? activeThread.id : `temp_${Date.now()}`;
    let currentAssistantId = `temp_asst_${Date.now()}`;
    const nowIso = new Date().toISOString();

    const userMessage: ChatMessage = {
      id: `temp_user_${Date.now()}`,
      role: 'user',
      content: effectiveMessage,
      timestamp: nowIso,
    };
    const placeholderAssistant: ChatMessage = {
      id: currentAssistantId,
      role: 'assistant',
      content: '',
      timestamp: nowIso,
    };

    setDraftPrompt('');
    setPendingAttachments([]);
    setThreadActionError(null);
    setIsStreaming(true);

    if (isNewThread) {
      const optimisticThread: ThreadRecord = {
        id: currentThreadId,
        title: effectiveMessage.slice(0, 48) || 'New chat',
        isTitleCustom: false,
        agentId: activeAgentId,
        ownerType: identity?.ownerType ?? 'public',
        ownerId: identity?.ownerId ?? 'public',
        isPinned: false,
        createdAt: nowIso,
        updatedAt: nowIso,
        messages: [userMessage, placeholderAssistant],
      };
      setThreads((prev) => [optimisticThread, ...prev]);
      setActiveThreadId(currentThreadId);
    } else {
      setThreads((prev) =>
        prev.map((thread) =>
          thread.id === currentThreadId
            ? {
                ...thread,
                updatedAt: nowIso,
                messages: [...thread.messages, userMessage, placeholderAssistant],
              }
            : thread,
        ),
      );
    }

    try {
      const activeRagDocIds = ragDocs.filter((doc) => doc.active).map((doc) => doc.id);
      const stream = streamChatTurn({
        thread_id: isNewThread ? undefined : currentThreadId,
        agent_id: currentAgent.id,
        model_id: activeModel.id,
        message: effectiveMessage,
        toggles: {
          web_search: toggles.webSearch,
          rag: toggles.rag || activeRagDocIds.length > 0,
          voice_auto_speak: toggles.voiceAutoSpeak,
        },
        attachment_ids: [...activeRagDocIds, ...attachmentIds],
        location: currentAgent.id === 'weather' && geoLocation ? geoLocation : undefined,
      });

      for await (const event of stream) {
        if (event.type === 'turn.started') {
          const prevThreadId = currentThreadId;
          const prevAssistantId = currentAssistantId;
          currentThreadId = event.thread_id;
          currentAssistantId = event.turn_id;

          setActiveThreadId(currentThreadId);
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === prevThreadId
                ? {
                    ...thread,
                    id: currentThreadId,
                    messages: thread.messages.map((msg) =>
                      msg.id === prevAssistantId ? { ...msg, id: currentAssistantId } : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'token.delta') {
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === currentThreadId
                ? {
                    ...thread,
                    messages: thread.messages.map((msg) =>
                      msg.id === currentAssistantId
                        ? { ...msg, content: msg.content + event.delta }
                        : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'artifact.ready') {
          const artifact: Artifact = event.artifact;
          setActivePanelTab(
            artifact.kind === 'sheet'
              ? 'sheets'
              : artifact.kind === 'rag_doc'
                ? 'rag'
                : 'code',
          );
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === currentThreadId
                ? {
                    ...thread,
                    messages: thread.messages.map((msg) =>
                      msg.id === currentAssistantId
                        ? { ...msg, artifacts: [...(msg.artifacts ?? []), artifact] }
                        : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'turn.completed') {
          const completedMsg = mapTurnDtoToMessage(event.turn);
          if (
            toggles.voiceAutoSpeak &&
            completedMsg.content.trim() &&
            typeof window !== 'undefined' &&
            'speechSynthesis' in window &&
            typeof SpeechSynthesisUtterance !== 'undefined'
          ) {
            window.speechSynthesis.cancel();
            window.speechSynthesis.speak(new SpeechSynthesisUtterance(completedMsg.content));
          }
          const completedThreadId = event.thread_id;
          setThreads((prev) =>
            prev.map((thread) => {
              if (thread.id !== currentThreadId && thread.id !== completedThreadId) {
                return thread;
              }
              return {
                ...thread,
                id: completedThreadId,
                title:
                  event.refined_title && !thread.isTitleCustom
                    ? event.refined_title
                    : thread.title,
                updatedAt: completedMsg.timestamp,
                messages: thread.messages.map((msg) =>
                  msg.id === currentAssistantId ? completedMsg : msg,
                ),
              };
            }),
          );
          setIdentity((prev) =>
            prev && prev.quota
              ? {
                  ...prev,
                  quota: {
                    ...prev.quota,
                    turnsUsed: prev.quota.turnsUsed + 1,
                    threadsUsed: isNewThread ? prev.quota.threadsUsed + 1 : prev.quota.threadsUsed,
                  },
                }
              : prev,
          );
        } else if (event.type === 'turn.failed') {
          setThreadActionError(event.message);
        }
      }
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : 'Unable to complete chat turn';
      setThreadActionError(message);
      setThreads((prev) =>
        prev
          .map((thread) =>
            thread.id === currentThreadId
              ? {
                  ...thread,
                  messages: thread.messages.filter(
                    (msg) => !(msg.id === currentAssistantId && msg.content === ''),
                  ),
                }
              : thread,
          )
          .filter((thread) => !(isNewThread && thread.id === currentThreadId && thread.messages.length === 0)),
      );
    } finally {
      setIsStreaming(false);
    }
  };

  const activeThreadArtifacts: Artifact[] =
    activeThread?.messages.flatMap((msg) => msg.artifacts ?? []) ?? [];

  const quota = identity?.quota;

  return (
    <div
      data-testid="hub-shell"
      data-theme-mode={themeMode}
      className={`flex h-screen w-full overflow-hidden transition-colors duration-200 ${theme.rootBg}`}
    >
      {/* Mobile Sidebar Backdrop */}
      {isSidebarOpen && (
        <button
          type="button"
          aria-label="Close sidebar overlay"
          onClick={() => setIsSidebarOpen(false)}
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
        />
      )}

      {/* Left Column: 288px Sidebar */}
      <aside
        ref={sidebarRef}
        aria-label="Thread history sidebar"
        className={`fixed inset-y-0 left-0 z-40 flex w-[288px] shrink-0 flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          isSidebarOpen ? 'translate-x-0' : '-translate-x-full'
        } ${theme.sidebarBg}`}
      >
        <div className={`flex h-14 items-center justify-between border-b px-4 ${theme.divider}`}>
          <div className="flex items-center gap-2.5">
            <span
              className={`flex h-7 w-7 items-center justify-center rounded-lg text-xs font-bold ${theme.brandBadge}`}
            >
              9A
            </span>
            <span className={`text-sm ${theme.headingFont}`}>9-Agent AI Hub</span>
          </div>
          <button
            ref={closeSidebarBtnRef}
            type="button"
            aria-label="Close sidebar"
            onClick={() => setIsSidebarOpen(false)}
            className={`rounded-lg p-1.5 lg:hidden ${theme.mutedText}`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-3">
          <button
            type="button"
            onClick={handleNewChat}
            className={`flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition ${theme.pillIdle}`}
          >
            <Plus className="h-4 w-4" />
            <span>New chat</span>
          </button>
        </div>

        <SidebarThreadList
          theme={theme}
          threads={threads}
          activeThreadId={activeThreadId}
          authMode={identity?.ownerType ?? 'public'}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onSelectThread={handleSelectThread}
          onTogglePin={handleTogglePin}
          onRenameThread={handleRenameThread}
          onDeleteThread={handleDeleteThread}
        />

        {/* Bottom Visitor Identity / Guest Sandbox Quota Card */}
        <div className={`border-t p-3 ${theme.divider}`}>
          <div className={`rounded-xl p-3 text-xs ${theme.cardSurface}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-medium">
                <ShieldCheck className={`h-3.5 w-3.5 ${theme.accentText}`} />
                {identity?.ownerType === 'oauth' ? 'Google Account' : 'Guest Sandbox'}
              </span>
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${theme.pillIdle}`}>
                {identity?.ownerType === 'oauth' ? 'OAuth' : 'Public'}
              </span>
            </div>

            {identity?.ownerType === 'oauth' ? (
              <div className={`mt-2 space-y-2 ${theme.mutedText}`}>
                <div className="truncate">
                  <p className="font-medium text-inherit">{identity.displayName || 'Signed in'}</p>
                  {identity.email && <p className="truncate text-[11px] opacity-80">{identity.email}</p>}
                </div>
                <button
                  type="button"
                  disabled={isAuthBusy}
                  onClick={() => void handleSignOut()}
                  className={`flex w-full items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Sign out</span>
                </button>
              </div>
            ) : quota ? (
              <div className={`mt-2 space-y-2 ${theme.mutedText}`}>
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <span>Turns</span>
                    <span data-testid="quota-turns">
                      {quota.turnsUsed} / {quota.turnsLimit} turns · {quota.windowHours}h
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Active threads</span>
                    <span data-testid="quota-threads">
                      {quota.threadsUsed} / {quota.threadsLimit} threads
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={isAuthBusy}
                  onClick={handleGoogleSignIn}
                  className={`flex w-full items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
                >
                  <LogIn className="h-3.5 w-3.5" />
                  <span>Sign in with Google</span>
                </button>
              </div>
            ) : identityError ? (
              <p className="mt-2 text-amber-400">{identityError}</p>
            ) : (
              <p className={`mt-2 ${theme.mutedText}`}>Connecting visitor session...</p>
            )}
          </div>
        </div>
      </aside>

      {/* Center Column: Top Header + Message Stage + Composer */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header
          className={`flex h-14 shrink-0 items-center justify-between px-4 ${theme.headerBg}`}
        >
          <div className="flex items-center gap-2.5">
            <button
              ref={openSidebarBtnRef}
              type="button"
              aria-label="Open sidebar"
              onClick={() => setIsSidebarOpen(true)}
              className={`rounded-lg p-1.5 lg:hidden ${theme.mutedText}`}
            >
              <Menu className="h-5 w-5" />
            </button>
            <ModelPickerDropdown
              theme={theme}
              cloudModels={modelsCatalog.cloud}
              localModels={modelsCatalog.local}
              activeModel={activeModel}
              localRuntimeStatus={localRuntimeStatus}
              onSelectModel={setSelectedModelId}
              onProbeLocalRuntime={handleProbeLocalRuntime}
            />
          </div>

          <div className="flex items-center gap-2">
            <span
              data-testid="auth-tier-pill"
              className={`hidden rounded-full px-2.5 py-1 text-xs font-medium sm:inline-flex ${theme.pillIdle}`}
            >
              {identity?.ownerType === 'oauth'
                ? identity.displayName || 'Signed In'
                : 'Guest Sandbox'}
            </span>

            <button
              type="button"
              aria-label={`Switch to ${themeMode === 'dark' ? 'Editorial light' : 'Slate dark'} theme`}
              onClick={toggleTheme}
              className={`flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
            >
              {themeMode === 'dark' ? (
                <>
                  <Sun className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Editorial</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Slate</span>
                </>
              )}
            </button>

            <button
              ref={openWorkspaceBtnRef}
              type="button"
              aria-label={isRightPanelOpen ? 'Close workspace panel' : 'Open workspace panel'}
              onClick={() => setIsRightPanelOpen((prev) => !prev)}
              className={`rounded-xl p-1.5 transition ${theme.pillIdle}`}
            >
              {isRightPanelOpen ? (
                <PanelRightClose className="h-4 w-4" />
              ) : (
                <PanelRightOpen className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        {/* Message Stream Area */}
        <div className="flex-1 overflow-y-auto px-4 py-8">
          {threadActionError && (
            <div
              role="alert"
              className="mx-auto mb-4 flex max-w-3xl items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
            >
              <span>{threadActionError}</span>
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => setThreadActionError(null)}
                className="ml-2 rounded p-0.5 hover:bg-white/10"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {activeThread && activeThread.messages.length > 0 ? (
            <ChatMessageList
              theme={theme}
              messages={activeThread.messages}
              isStreaming={isStreaming}
              onOpenPanel={handleOpenPanelForTab}
            />
          ) : (
            <div className="mx-auto flex h-full max-w-3xl flex-col items-center justify-center text-center">
              <div
                className={`mb-4 flex h-12 w-12 items-center justify-center rounded-2xl text-base font-bold ${theme.brandBadge}`}
              >
                9A
              </div>
              <h1 className={`text-2xl ${theme.headingFont}`}>9-Agent AI Hub</h1>
              <p className={`mt-2 max-w-md text-sm ${theme.mutedText}`}>
                Switch seamlessly between Cloud and Local models with persistent per-user thread
                history.
              </p>
            </div>
          )}
        </div>

        {/* Composer */}
        <div className="shrink-0 px-4 pb-5 pt-2">
          <GuardrailBanner
            theme={theme}
            issue={compatibilityIssue}
            onSelectModel={setSelectedModelId}
          />
          <div className={`relative mx-auto max-w-3xl p-3 ${theme.composerWrap}`}>
            {isAgentMenuOpen && (
              <div
                role="menu"
                aria-label="Specialized Agent selector"
                className={`absolute bottom-full left-0 z-30 mb-2 w-72 rounded-2xl border p-2 shadow-2xl ${theme.popoverBg}`}
              >
                <p className={`px-2 py-1 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}>
                  {isAgentLocked
                    ? 'Switching agent starts a new thread'
                    : 'Select Specialized Agent'}
                </p>
                <div className="mt-1 space-y-0.5">
                  {SPECIALIZED_AGENTS.map((agent) => {
                    const Icon = agent.icon;
                    const selected = currentAgent.id === agent.id;
                    return (
                      <button
                        key={agent.id}
                        type="button"
                        role="menuitem"
                        onClick={() => handleSelectAgent(agent.id)}
                        className={`flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-xs transition ${
                          selected ? theme.sidebarActiveItem : theme.sidebarIdleItem
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        <div className="min-w-0 flex-1">
                          <div className="font-medium">
                            {agent.number} · {agent.name}
                          </div>
                          <div className={`truncate text-[10px] ${theme.mutedText}`}>
                            {agent.description}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {((currentAgent.id === 'weather' && geoLocation) ||
              pendingAttachments.length > 0 ||
              multimodalNotice) && (
              <div className="mb-2 flex flex-wrap items-center gap-2 px-2">
                {currentAgent.id === 'weather' && geoLocation && (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                      theme.isDark
                        ? 'border-sky-500/30 bg-sky-500/15 text-sky-200'
                        : 'border-sky-300 bg-sky-50 text-sky-800'
                    }`}
                  >
                    <MapPin className="h-3 w-3" />
                    <span>
                      GPS: {geoLocation.latitude.toFixed(2)}, {geoLocation.longitude.toFixed(2)}
                    </span>
                    <button
                      type="button"
                      aria-label="Clear GPS location"
                      onClick={() => setGeoLocation(null)}
                      className="ml-0.5 rounded-full hover:opacity-80"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                )}
                {pendingAttachments.map((att) => (
                  <span
                    key={att.id}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-1 text-[11px] font-medium ${
                      theme.isDark
                        ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-200'
                        : 'border-emerald-300 bg-emerald-50 text-emerald-800'
                    }`}
                  >
                    {att.url && (
                      <img
                        src={att.url}
                        alt={att.filename}
                        className="h-5 w-5 rounded-full object-cover"
                      />
                    )}
                    <span className="max-w-[140px] truncate">{att.filename}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${att.filename}`}
                      onClick={() =>
                        setPendingAttachments((prev) => prev.filter((item) => item.id !== att.id))
                      }
                      className="ml-0.5 rounded-full hover:opacity-80"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
                {multimodalNotice && (
                  <span className="text-[11px] text-amber-400" role="status">
                    {multimodalNotice}
                  </span>
                )}
              </div>
            )}

            <textarea
              rows={2}
              value={draftPrompt}
              onChange={(e) => setDraftPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void handleSendMessage();
                }
              }}
              placeholder="Message 9-Agent AI Hub..."
              aria-label="Message input"
              className={`w-full resize-none bg-transparent px-2 py-1 text-sm outline-none ${theme.inputText}`}
            />
            <div className="mt-2 flex items-center justify-between px-1">
              <div className="flex items-center gap-2">
                <button
                  ref={agentTriggerBtnRef}
                  type="button"
                  aria-label="Choose Specialized Agent"
                  onClick={() => setIsAgentMenuOpen((prev) => !prev)}
                  className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium transition ${theme.pillIdle}`}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span data-testid="active-agent-label">{currentAgent.name}</span>
                  {isAgentLocked && (
                    <Lock
                      aria-label="Agent locked to thread"
                      data-testid="agent-lock-indicator"
                      className="h-3 w-3 text-amber-400"
                    />
                  )}
                </button>

                <button
                  type="button"
                  aria-pressed={toggles.webSearch}
                  onClick={() =>
                    setToggles((prev) => ({ ...prev, webSearch: !prev.webSearch }))
                  }
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition ${
                    toggles.webSearch ? 'bg-sky-600 text-white' : theme.pillIdle
                  }`}
                >
                  <Globe className="h-3.5 w-3.5" />
                  <span>Web Search</span>
                </button>

                <button
                  type="button"
                  aria-pressed={toggles.rag}
                  onClick={() => setToggles((prev) => ({ ...prev, rag: !prev.rag }))}
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition ${
                    toggles.rag ? 'bg-amber-600 text-white' : theme.pillIdle
                  }`}
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>RAG</span>
                </button>

                <button
                  type="button"
                  aria-label="Toggle spoken playback on replies"
                  aria-pressed={toggles.voiceAutoSpeak}
                  onClick={() =>
                    setToggles((prev) => ({ ...prev, voiceAutoSpeak: !prev.voiceAutoSpeak }))
                  }
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition ${
                    toggles.voiceAutoSpeak ? 'bg-violet-600 text-white' : theme.pillIdle
                  }`}
                >
                  {toggles.voiceAutoSpeak ? (
                    <Volume2 className="h-3.5 w-3.5" />
                  ) : (
                    <VolumeX className="h-3.5 w-3.5" />
                  )}
                  <span className="hidden md:inline">Speak</span>
                </button>

                {currentAgent.id === 'weather' && (
                  <button
                    type="button"
                    aria-label="Use browser GPS location"
                    aria-pressed={Boolean(geoLocation)}
                    onClick={handleRequestGeolocation}
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition ${
                      geoLocation ? 'bg-sky-600 text-white' : theme.pillIdle
                    }`}
                  >
                    <MapPin className="h-3.5 w-3.5" />
                    <span className="hidden md:inline">GPS</span>
                  </button>
                )}

                {currentAgent.id === 'food' && (
                  <>
                    <input
                      ref={imageInputRef}
                      type="file"
                      accept="image/*"
                      aria-label="Upload meal image"
                      className="hidden"
                      onChange={(e) => void handleImageFileChange(e)}
                    />
                    <button
                      type="button"
                      aria-label="Attach meal photo"
                      disabled={isUploadingImage}
                      onClick={() => imageInputRef.current?.click()}
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition disabled:opacity-50 ${theme.pillIdle}`}
                    >
                      <Camera className="h-3.5 w-3.5" />
                      <span className="hidden md:inline">
                        {isUploadingImage ? 'Uploading…' : 'Photo'}
                      </span>
                    </button>
                  </>
                )}
              </div>
              <div className="relative flex shrink-0 items-center gap-1.5">
                {isVoiceSheetOpen && (
                  <LiveVoiceCard
                    theme={theme}
                    isListening={isListening}
                    voiceAutoSpeak={toggles.voiceAutoSpeak}
                    samplePrompts={[
                      'Summarize my last 3 updates',
                      'Check weather in Cairo today',
                      'Explain this in 2 bullets',
                    ]}
                    onToggleListening={() => void handleToggleListening()}
                    onToggleAutoSpeak={() =>
                      setToggles((prev) => ({
                        ...prev,
                        voiceAutoSpeak: !prev.voiceAutoSpeak,
                      }))
                    }
                    onSelectSample={(sample) => {
                      setDraftPrompt(sample);
                      setIsListening(false);
                      setIsVoiceSheetOpen(false);
                    }}
                    onClose={() => {
                      setIsListening(false);
                      setIsVoiceSheetOpen(false);
                    }}
                  />
                )}

                <button
                  ref={liveVoiceTriggerBtnRef}
                  type="button"
                  aria-label="Toggle Live Voice panel"
                  aria-expanded={isVoiceSheetOpen}
                  onClick={() => setIsVoiceSheetOpen((prev) => !prev)}
                  title="Open Gemini-style Live Voice & Sample view"
                  className={`flex h-8 cursor-pointer items-center gap-1.5 rounded-full px-2.5 text-xs font-medium transition ${
                    isVoiceSheetOpen || isListening
                      ? 'bg-gradient-to-r from-violet-600 to-sky-500 text-white shadow-md'
                      : theme.pillIdle
                  }`}
                >
                  <AudioLines className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Live</span>
                </button>

                <button
                  type="button"
                  aria-label="Send message"
                  onClick={() => void handleSendMessage()}
                  disabled={
                    (!draftPrompt.trim() && pendingAttachments.length === 0) ||
                    Boolean(compatibilityIssue) ||
                    isStreaming
                  }
                  className={`flex h-8 w-8 items-center justify-center rounded-full transition disabled:opacity-40 ${theme.sendBtn}`}
                >
                  <ArrowUp className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* Right Column: 390px Collapsible Workspace Panel */}
      {isRightPanelOpen && (
        <button
          type="button"
          aria-label="Close workspace overlay"
          onClick={() => setIsRightPanelOpen(false)}
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
        />
      )}
      {isRightPanelOpen && (
        <RightWorkspacePanel
          theme={theme}
          activeTab={activePanelTab}
          artifacts={activeThreadArtifacts}
          authMode={identity?.ownerType ?? 'public'}
          sheetName={sheetName}
          sheetMode={sheetMode}
          sheetRows={sheetRows}
          isSavingSheet={isSavingSheet}
          sheetSaveStatus={sheetSaveStatus}
          ragDocs={ragDocs}
          isUploadingRag={isUploadingRag}
          ragUploadError={ragUploadError}
          onUploadRagPdf={(file) => {
            setIsUploadingRag(true);
            setRagUploadError(null);
            void uploadRagDocument(file)
              .then((dto) => {
                setRagDocs((prev) => [
                  {
                    id: dto.id,
                    name: dto.name,
                    pages: dto.pages,
                    chunks: dto.chunks,
                    size: dto.size,
                    status: dto.status,
                    active: true,
                  },
                  ...prev,
                ]);
              })
              .catch((err) => {
                setRagUploadError(err instanceof Error ? err.message : 'PDF upload failed');
              })
              .finally(() => {
                setIsUploadingRag(false);
              });
          }}
          onToggleRagDoc={(docId) => {
            setRagDocs((prev) =>
              prev.map((doc) => (doc.id === docId ? { ...doc, active: !doc.active } : doc)),
            );
          }}
          onSheetCellChange={(rowId, field, value) => {
            setSheetSaveStatus('idle');
            const next = sheetRowsRef.current.map((row) =>
              row.id === rowId ? { ...row, [field]: value } : row,
            );
            sheetRowsRef.current = next;
            setSheetRows(next);
          }}
          onToggleSheetRowStatus={(rowId) => {
            setSheetSaveStatus('idle');
            const next: SheetRow[] = sheetRowsRef.current.map((row) =>
              row.id === rowId
                ? { ...row, status: row.status === 'Active' ? 'Review' : 'Active' }
                : row,
            );
            sheetRowsRef.current = next;
            setSheetRows(next);
          }}
          onAddSheetRow={() => {
            setSheetSaveStatus('idle');
            const next: SheetRow[] = [
              ...sheetRowsRef.current,
              {
                id: sheetRowsRef.current.reduce((max, row) => Math.max(max, row.id), 0) + 1,
                service: 'New Service',
                category: 'General',
                monthly: '$0',
                status: 'Review',
              },
            ];
            sheetRowsRef.current = next;
            setSheetRows(next);
          }}
          onSaveSheet={() => {
            setIsSavingSheet(true);
            setSheetSaveStatus('idle');
            void saveSheetsWorkspace(sheetName, sheetRowsRef.current)
              .then((updated) => {
                setSheetName(updated.sheet_name);
                setSheetMode(updated.mode);
                sheetRowsRef.current = updated.rows;
                setSheetRows(updated.rows);
                setSheetSaveStatus('saved');
              })
              .catch(() => {
                setSheetSaveStatus('error');
              })
              .finally(() => {
                setIsSavingSheet(false);
              });
          }}
          onSelectTab={setActivePanelTab}
          onClose={() => setIsRightPanelOpen(false)}
        />
      )}
    </div>
  );
}
