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
import { SPECIALIZED_AGENTS } from '../../config/agents';
import { useBudget } from '../../hooks/useBudget';
import { useMediaCapture } from '../../hooks/useMediaCapture';
import { useModelCatalog } from '../../hooks/useModelCatalog';
import { useThreadTurnController } from '../../hooks/useThreadTurnController';
import { useVisitorSession } from '../../hooks/useVisitorSession';
import { useWorkspacePanel } from '../../hooks/useWorkspacePanel';
import { getHubTheme } from '../../styles/themes';
import type { ComposerToggles, RightPanelTab, ThemeMode } from '../../types/domain';
import { ChatMessageList } from '../chat/ChatMessageList';
import { LiveVoiceCard } from '../chat/LiveVoiceCard';
import { BudgetMeter } from '../models/BudgetMeter';
import {
  GuardrailBanner,
  RuntimeGuardrailBanner,
  getCompatibilityIssue,
} from '../models/GuardrailBanner';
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

  const openSidebarBtnRef = useRef<HTMLButtonElement | null>(null);
  const closeSidebarBtnRef = useRef<HTMLButtonElement | null>(null);
  const sidebarRef = useRef<HTMLElement | null>(null);
  const openWorkspaceBtnRef = useRef<HTMLButtonElement | null>(null);
  const agentTriggerBtnRef = useRef<HTMLButtonElement | null>(null);
  const liveVoiceTriggerBtnRef = useRef<HTMLButtonElement | null>(null);
  const onSignedOutRef = useRef<(() => Promise<void>) | null>(null);

  const visitor = useVisitorSession({
    onSignedOut: () => onSignedOutRef.current?.(),
  });
  const budgetState = useBudget();
  const modelCatalog = useModelCatalog();
  const workspace = useWorkspacePanel();
  const media = useMediaCapture({
    onTranscript: (transcript) => setDraftPrompt(transcript),
  });

  // Compute compatibility issue using current agent & pending attachments;
  // note: activeThread's agentId is resolved inside useThreadTurnController,
  // so we pass compatibilityIssue via a helper or compute after controller.
  // To avoid circularity, compute compatibilityIssue after threadController
  // and pass a ref or check inside handleSendMessage via a ref.
  const compatibilityIssueRef = useRef<ReturnType<typeof getCompatibilityIssue>>(null);

  const threadController = useThreadTurnController({
    identity: visitor.identity,
    activeModel: modelCatalog.activeModel,
    get compatibilityIssue() {
      return compatibilityIssueRef.current;
    },
    toggles,
    activeRagDocIds: workspace.activeRagDocIds,
    pendingAttachments: media.pendingAttachments,
    geoLocation: media.geoLocation,
    draftPrompt,
    setDraftPrompt,
    clearPendingAttachments: media.clearPendingAttachments,
    onArtifactReady: (artifact) => {
      setActivePanelTab(
        artifact.kind === 'sheet' ? 'sheets' : artifact.kind === 'rag_doc' ? 'rag' : 'code',
      );
    },
    onTurnCompleted: (assistantContent, isNewThread) => {
      if (toggles.voiceAutoSpeak) {
        media.speakAssistantReply(assistantContent);
      }
      visitor.incrementGuestTurnsUsed(isNewThread);
      void budgetState.refreshBudget();
    },
    onThreadSelected: () => setIsSidebarOpen(false),
    onNewChat: () => {
      setIsAgentMenuOpen(false);
      setIsSidebarOpen(false);
    },
    onAgentSelected: () => setIsAgentMenuOpen(false),
  });

  onSignedOutRef.current = async () => {
    await threadController.refreshThreads();
    threadController.setActiveThreadId(null);
  };

  const theme = getHubTheme(themeMode);
  const { activeThread, currentAgent, isAgentLocked } = threadController;

  const compatibilityIssue = getCompatibilityIssue({
    activeModel: modelCatalog.activeModel,
    allModels: modelCatalog.allModels,
    localRuntimeStatus: modelCatalog.localRuntimeStatus,
    agentName: currentAgent.name,
    requiresTools: currentAgent.requiresTools,
    requiresVision: currentAgent.requiresVision || media.pendingAttachments.length > 0,
  });
  compatibilityIssueRef.current = compatibilityIssue;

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
        media.setIsListening(false);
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
  }, [isAgentMenuOpen, isVoiceSheetOpen, isSidebarOpen, isRightPanelOpen, media]);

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

  const handleOpenPanelForTab = (tab: RightPanelTab) => {
    setActivePanelTab(tab);
    setIsRightPanelOpen(true);
  };

  const quota = visitor.identity?.quota;

  return (
    <div
      data-testid="hub-shell"
      data-theme-mode={themeMode}
      className={`flex h-dvh w-full overflow-hidden transition-colors duration-200 ${theme.rootBg}`}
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
            onClick={threadController.handleNewChat}
            className={`flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition ${theme.pillIdle}`}
          >
            <Plus className="h-4 w-4" />
            <span>New chat</span>
          </button>
        </div>

        <SidebarThreadList
          theme={theme}
          threads={threadController.threads}
          activeThreadId={threadController.activeThreadId}
          authMode={visitor.identity?.ownerType ?? 'public'}
          searchQuery={threadController.searchQuery}
          onSearchChange={threadController.setSearchQuery}
          onSelectThread={threadController.handleSelectThread}
          onTogglePin={threadController.handleTogglePin}
          onRenameThread={threadController.handleRenameThread}
          onDeleteThread={threadController.handleDeleteThread}
        />

        {/* Bottom Visitor Identity / Guest Sandbox Quota Card */}
        <div className={`border-t p-3 ${theme.divider}`}>
          <BudgetMeter
            theme={theme}
            budget={budgetState.budget}
            selectedCurrency={budgetState.selectedCurrency}
            onSelectCurrency={budgetState.setSelectedCurrency}
          />
          <div className={`mt-2 rounded-xl p-3 text-xs ${theme.cardSurface}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-medium">
                <ShieldCheck className={`h-3.5 w-3.5 ${theme.accentText}`} />
                {visitor.identity?.ownerType === 'oauth' ? 'Google Account' : 'Guest Sandbox'}
              </span>
              <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${theme.pillIdle}`}>
                {visitor.identity?.ownerType === 'oauth' ? 'OAuth' : 'Public'}
              </span>
            </div>

            {visitor.identity?.ownerType === 'oauth' ? (
              <div className={`mt-2 space-y-2 ${theme.mutedText}`}>
                <div className="truncate">
                  <p className="font-medium text-inherit">
                    {visitor.identity.displayName || 'Signed in'}
                  </p>
                  {visitor.identity.email && (
                    <p className="truncate text-[11px] opacity-80">{visitor.identity.email}</p>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span>Google Workspace</span>
                  <span
                    data-testid="workspace-status-badge"
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      visitor.identity.workspaceConnected
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : theme.pillIdle
                    }`}
                  >
                    {visitor.identity.workspaceConnected ? 'Connected' : 'Sandbox Fallback'}
                  </span>
                </div>
                <button
                  type="button"
                  disabled={visitor.isAuthBusy}
                  onClick={() =>
                    void (visitor.identity?.workspaceConnected
                      ? visitor.handleDisconnectWorkspace()
                      : visitor.handleConnectWorkspace())
                  }
                  className={`flex w-full items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
                >
                  <span>
                    {visitor.identity.workspaceConnected
                      ? 'Disconnect Workspace'
                      : 'Connect Google Workspace'}
                  </span>
                </button>
                <button
                  type="button"
                  disabled={visitor.isAuthBusy}
                  onClick={() => void visitor.handleSignOut()}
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
                  disabled={visitor.isAuthBusy}
                  onClick={visitor.handleGoogleSignIn}
                  className={`flex w-full items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
                >
                  <LogIn className="h-3.5 w-3.5" />
                  <span>Sign in with Google</span>
                </button>
              </div>
            ) : (
              <p className={`mt-2 ${theme.mutedText}`}>Connecting visitor session...</p>
            )}
            {visitor.identityError && (
              <div
                role="alert"
                className="mt-2 flex items-start justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2 py-1.5 text-[11px] text-amber-300"
              >
                <span>{visitor.identityError}</span>
                <button
                  type="button"
                  onClick={visitor.dismissIdentityError}
                  aria-label="Dismiss authentication error"
                  className="shrink-0 font-semibold hover:text-amber-100"
                >
                  ×
                </button>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Center Column: Top Header + Message Stage + Composer */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header
          className={`flex h-14 shrink-0 items-center justify-between gap-2 px-3 sm:px-4 ${theme.headerBg}`}
        >
          <div className="flex min-w-0 flex-1 items-center gap-2 sm:gap-2.5">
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
              cloudModels={modelCatalog.modelsCatalog.cloud}
              localModels={modelCatalog.modelsCatalog.local}
              activeModel={modelCatalog.activeModel}
              localRuntimeStatus={modelCatalog.localRuntimeStatus}
              onSelectModel={modelCatalog.setSelectedModelId}
              onProbeLocalRuntime={modelCatalog.handleProbeLocalRuntime}
            />
          </div>

          <div className="flex items-center gap-2">
            <span
              data-testid="auth-tier-pill"
              className={`hidden rounded-full px-2.5 py-1 text-xs font-medium sm:inline-flex ${theme.pillIdle}`}
            >
              {visitor.identity?.ownerType === 'oauth'
                ? visitor.identity.displayName || 'Signed In'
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
          {threadController.threadActionError && (
            <div
              role="alert"
              className="mx-auto mb-4 flex max-w-3xl items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
            >
              <span>{threadController.threadActionError}</span>
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => threadController.setThreadActionError(null)}
                className="ml-2 rounded p-0.5 hover:bg-white/10"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {threadController.isThreadLoading ? (
            <div
              role="status"
              aria-label="Loading conversation"
              className="mx-auto flex h-full max-w-3xl items-center justify-center text-sm"
            >
              <span className={theme.mutedText}>Loading conversation...</span>
            </div>
          ) : activeThread && activeThread.messages.length > 0 ? (
            <ChatMessageList
              theme={theme}
              messages={activeThread.messages}
              isStreaming={threadController.isStreaming}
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
        <div className="shrink-0 px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-4 sm:pb-5">
          <RuntimeGuardrailBanner
            theme={theme}
            guardrail={threadController.runtimeGuardrail}
            selectedCurrency={budgetState.selectedCurrency}
            onSwitchToFallback={(modelId) => {
              modelCatalog.setSelectedModelId(modelId);
              threadController.setRuntimeGuardrail(null);
            }}
            onDismiss={() => threadController.setRuntimeGuardrail(null)}
          />
          <GuardrailBanner
            theme={theme}
            issue={compatibilityIssue}
            onSelectModel={modelCatalog.setSelectedModelId}
          />
          <div className={`relative mx-auto max-w-3xl p-2.5 sm:p-3 ${theme.composerWrap}`}>
            {isAgentMenuOpen && (
              <div
                role="menu"
                aria-label="Specialized Agent selector"
                className={`absolute bottom-full left-0 z-30 mb-2 w-72 max-w-[calc(100vw-2rem)] rounded-2xl border p-2 shadow-2xl ${theme.popoverBg}`}
              >
                <p
                  className={`px-2 py-1 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}
                >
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
                        onClick={() => threadController.handleSelectAgent(agent.id)}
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

            {((currentAgent.id === 'weather' && media.geoLocation) ||
              media.pendingAttachments.length > 0 ||
              media.multimodalNotice) && (
              <div className="mb-2 flex flex-wrap items-center gap-2 px-2">
                {currentAgent.id === 'weather' && media.geoLocation && (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
                      theme.isDark
                        ? 'border-sky-500/30 bg-sky-500/15 text-sky-200'
                        : 'border-sky-300 bg-sky-50 text-sky-800'
                    }`}
                  >
                    <MapPin className="h-3 w-3" />
                    <span>
                      GPS: {media.geoLocation.latitude.toFixed(2)},{' '}
                      {media.geoLocation.longitude.toFixed(2)}
                    </span>
                    <button
                      type="button"
                      aria-label="Clear GPS location"
                      onClick={() => media.setGeoLocation(null)}
                      className="ml-0.5 rounded-full hover:opacity-80"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                )}
                {media.pendingAttachments.map((att) => (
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
                        media.setPendingAttachments((prev) =>
                          prev.filter((item) => item.id !== att.id),
                        )
                      }
                      className="ml-0.5 rounded-full hover:opacity-80"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
                {media.multimodalNotice && (
                  <span className="text-[11px] text-amber-400" role="status">
                    {media.multimodalNotice}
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
                  void threadController.handleSendMessage();
                }
              }}
              placeholder="Message 9-Agent AI Hub..."
              aria-label="Message input"
              className={`w-full resize-none bg-transparent px-2 py-1 text-sm outline-none ${theme.inputText}`}
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-1">
              <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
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
                  <span className="sm:hidden">Search</span>
                  <span className="hidden sm:inline">Web Search</span>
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
                    aria-pressed={Boolean(media.geoLocation)}
                    onClick={media.handleRequestGeolocation}
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition ${
                      media.geoLocation ? 'bg-sky-600 text-white' : theme.pillIdle
                    }`}
                  >
                    <MapPin className="h-3.5 w-3.5" />
                    <span className="hidden md:inline">GPS</span>
                  </button>
                )}

                {currentAgent.id === 'food' && (
                  <>
                    <input
                      ref={media.imageInputRef}
                      type="file"
                      accept="image/*"
                      aria-label="Upload meal image"
                      className="hidden"
                      onChange={(e) => void media.handleImageFileChange(e)}
                    />
                    <button
                      type="button"
                      aria-label="Attach meal photo"
                      disabled={media.isUploadingImage}
                      onClick={() => media.imageInputRef.current?.click()}
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition disabled:opacity-50 ${theme.pillIdle}`}
                    >
                      <Camera className="h-3.5 w-3.5" />
                      <span className="hidden md:inline">
                        {media.isUploadingImage ? 'Uploading…' : 'Photo'}
                      </span>
                    </button>
                  </>
                )}
              </div>
              <div className="relative ml-auto flex shrink-0 items-center gap-1.5">
                {isVoiceSheetOpen && (
                  <LiveVoiceCard
                    theme={theme}
                    isListening={media.isListening}
                    voiceAutoSpeak={toggles.voiceAutoSpeak}
                    samplePrompts={[
                      'Summarize my last 3 updates',
                      'Check weather in Cairo today',
                      'Explain this in 2 bullets',
                    ]}
                    onToggleListening={() => void media.handleToggleListening()}
                    onToggleAutoSpeak={() =>
                      setToggles((prev) => ({
                        ...prev,
                        voiceAutoSpeak: !prev.voiceAutoSpeak,
                      }))
                    }
                    onSelectSample={(sample) => {
                      setDraftPrompt(sample);
                      media.setIsListening(false);
                      setIsVoiceSheetOpen(false);
                    }}
                    onClose={() => {
                      media.setIsListening(false);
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
                    isVoiceSheetOpen || media.isListening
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
                  onClick={() => void threadController.handleSendMessage()}
                  disabled={
                    (!draftPrompt.trim() && media.pendingAttachments.length === 0) ||
                    Boolean(compatibilityIssue) ||
                    threadController.isStreaming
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
          className="fixed inset-0 z-30 bg-black/50 xl:hidden"
        />
      )}
      {isRightPanelOpen && (
        <RightWorkspacePanel
          theme={theme}
          activeTab={activePanelTab}
          artifacts={threadController.activeThreadArtifacts}
          authMode={visitor.identity?.ownerType ?? 'public'}
          sheetName={workspace.sheetName}
          sheetMode={workspace.sheetMode}
          sheetRows={workspace.sheetRows}
          isSavingSheet={workspace.isSavingSheet}
          sheetSaveStatus={workspace.sheetSaveStatus}
          ragDocs={workspace.ragDocs}
          isUploadingRag={workspace.isUploadingRag}
          ragUploadError={workspace.ragUploadError}
          onUploadRagPdf={workspace.onUploadRagPdf}
          onToggleRagDoc={workspace.onToggleRagDoc}
          onSheetCellChange={workspace.onSheetCellChange}
          onToggleSheetRowStatus={workspace.onToggleSheetRowStatus}
          onAddSheetRow={workspace.onAddSheetRow}
          onSaveSheet={workspace.onSaveSheet}
          onSelectTab={setActivePanelTab}
          onClose={() => setIsRightPanelOpen(false)}
        />
      )}
    </div>
  );
}
