import { useEffect, useState } from 'react';
import {
  ArrowUp,
  Code2,
  FileText,
  Menu,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  ShieldCheck,
  Sun,
  Table2,
  X,
} from 'lucide-react';
import { fetchAuthMe } from '../../api/auth';
import { fetchModels, refreshLocalModels } from '../../api/models';
import { getHubTheme } from '../../styles/themes';
import type { ModelsCatalog } from '../../types/api';
import type {
  LocalRuntimeStatus,
  ModelProfile,
  RightPanelTab,
  ThemeMode,
  VisitorIdentity,
} from '../../types/domain';
import { ModelPickerDropdown } from '../models/ModelPickerDropdown';

const THEME_STORAGE_KEY = 'hub_theme_mode';

function readInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') {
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
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [isRightPanelOpen, setIsRightPanelOpen] = useState(false);
  const [activePanelTab, setActivePanelTab] = useState<RightPanelTab>('sheets');
  const [draftPrompt, setDraftPrompt] = useState('');

  const theme = getHubTheme(themeMode);

  useEffect(() => {
    window.localStorage.setItem(THEME_STORAGE_KEY, themeMode);
    document.documentElement.dataset.theme = themeMode;
  }, [themeMode]);

  useEffect(() => {
    let cancelled = false;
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

  const toggleTheme = () => {
    setThemeMode((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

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
            className={`flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition ${theme.pillIdle}`}
          >
            <Plus className="h-4 w-4" />
            <span>New chat</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-3 py-2">
          <p className={`px-2 text-xs font-medium uppercase tracking-wider ${theme.mutedText}`}>
            History
          </p>
          <p className={`mt-3 px-2 text-xs ${theme.mutedText}`}>
            No threads yet. Start a conversation to create your first thread.
          </p>
        </div>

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

            {quota ? (
              <div className={`mt-2 space-y-1 ${theme.mutedText}`}>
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
        </div>

        {/* Composer */}
        <div className="shrink-0 px-4 pb-5 pt-2">
          <div className={`mx-auto max-w-3xl p-3 ${theme.composerWrap}`}>
            <textarea
              rows={2}
              value={draftPrompt}
              onChange={(e) => setDraftPrompt(e.target.value)}
              placeholder="Message 9-Agent AI Hub..."
              aria-label="Message input"
              className={`w-full resize-none bg-transparent px-2 py-1 text-sm outline-none ${theme.inputText}`}
            />
            <div className="mt-2 flex items-center justify-between px-1">
              <span className={`text-xs ${theme.mutedText}`}>
                General Assistant · Ready
              </span>
              <button
                type="button"
                aria-label="Send message"
                disabled={!draftPrompt.trim()}
                className={`flex h-8 w-8 items-center justify-center rounded-full transition disabled:opacity-40 ${theme.sendBtn}`}
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </main>

      {/* Right Column: 390px Collapsible Workspace Panel */}
      {isRightPanelOpen && (
        <aside
          aria-label="Workspace panel"
          className={`flex w-[390px] shrink-0 flex-col ${theme.panelBg}`}
        >
          <div className={`flex h-14 items-center justify-between border-b px-4 ${theme.divider}`}>
            <div className="flex items-center gap-1">
              {(
                [
                  { id: 'sheets', label: '03 Sheets', icon: Table2 },
                  { id: 'rag', label: '07 RAG Docs', icon: FileText },
                  { id: 'code', label: '09 Code', icon: Code2 },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                const active = activePanelTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActivePanelTab(tab.id)}
                    className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                      active ? theme.pillActive : theme.pillIdle
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-4">
            <div className={`rounded-xl p-4 text-xs ${theme.cardSurface}`}>
              <p className="font-medium">
                {activePanelTab === 'sheets' && '03 · Google Sheets Workspace'}
                {activePanelTab === 'rag' && '07 · RAG Document Index'}
                {activePanelTab === 'code' && '09 · Code & Live Preview'}
              </p>
              <p className={`mt-1.5 ${theme.mutedText}`}>
                Artifacts generated during your conversation will appear here.
              </p>
            </div>
          </div>
        </aside>
      )}
    </div>
  );
}
