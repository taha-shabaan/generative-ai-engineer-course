import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Brain,
  Check,
  ChevronDown,
  Cloud,
  Cpu,
  Eye,
  RefreshCw,
  Search,
  Sparkles,
  WifiOff,
  Wrench,
  Zap,
} from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { LocalRuntimeStatus, ModelProfile } from '../../types/domain';

interface ModelPickerDropdownProps {
  theme: HubThemeTokens;
  cloudModels: ModelProfile[];
  localModels: ModelProfile[];
  activeModel: ModelProfile | null;
  localRuntimeStatus: LocalRuntimeStatus;
  onSelectModel: (modelId: string) => void;
  onProbeLocalRuntime: () => void;
}

export function ModelPickerDropdown({
  theme,
  cloudModels,
  localModels,
  activeModel,
  localRuntimeStatus,
  onSelectModel,
  onProbeLocalRuntime,
}: ModelPickerDropdownProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;

    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    }

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  const normalizedQuery = query.trim().toLowerCase();

  const filteredCloud = useMemo(() => {
    if (!normalizedQuery) return cloudModels;
    return cloudModels.filter(
      (m) =>
        m.name.toLowerCase().includes(normalizedQuery) ||
        m.provider.toLowerCase().includes(normalizedQuery) ||
        m.id.toLowerCase().includes(normalizedQuery),
    );
  }, [cloudModels, normalizedQuery]);

  const filteredLocal = useMemo(() => {
    if (!normalizedQuery) return localModels;
    return localModels.filter(
      (m) =>
        m.name.toLowerCase().includes(normalizedQuery) ||
        m.provider.toLowerCase().includes(normalizedQuery) ||
        m.id.toLowerCase().includes(normalizedQuery),
    );
  }, [localModels, normalizedQuery]);

  const isLocalActiveOffline =
    activeModel?.tier === 'local' && localRuntimeStatus === 'offline';

  const renderCapabilityBadges = (model: ModelProfile) => (
    <div className="mt-1 flex flex-wrap items-center gap-1">
      {model.capabilities.tools && (
        <span
          className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[9px] font-medium ${
            theme.isDark ? 'bg-white/8 text-neutral-300' : 'bg-[#F3F1EC] text-[#44403C]'
          }`}
        >
          <Wrench className="h-2.5 w-2.5" /> Tools
        </span>
      )}
      {model.capabilities.vision && (
        <span
          className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[9px] font-medium ${
            theme.isDark
              ? 'bg-sky-500/15 text-sky-300'
              : 'border border-sky-200/70 bg-sky-50 text-sky-700'
          }`}
        >
          <Eye className="h-2.5 w-2.5" /> Vision
        </span>
      )}
      {model.capabilities.fast && (
        <span
          className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[9px] font-medium ${
            theme.isDark
              ? 'bg-emerald-500/15 text-emerald-300'
              : 'border border-emerald-200/70 bg-emerald-50 text-emerald-700'
          }`}
        >
          <Zap className="h-2.5 w-2.5" /> Fast
        </span>
      )}
      {model.capabilities.reasoning && (
        <span
          className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[9px] font-medium ${
            theme.isDark
              ? 'bg-violet-500/15 text-violet-300'
              : 'border border-violet-200/70 bg-violet-50 text-violet-700'
          }`}
        >
          <Brain className="h-2.5 w-2.5" /> Reasoning
        </span>
      )}
    </div>
  );

  const renderModelRow = (model: ModelProfile) => {
    const selected = activeModel?.id === model.id;
    const isOfflineLocal = model.tier === 'local' && localRuntimeStatus === 'offline';
    const isUnavailableCloud = model.tier === 'cloud' && !model.available;
    const isRowDisabled = isOfflineLocal || isUnavailableCloud;

    return (
      <button
        key={model.id}
        type="button"
        disabled={isRowDisabled}
        onClick={() => {
          onSelectModel(model.id);
          setOpen(false);
        }}
        className={`flex w-full items-start justify-between gap-2 rounded-xl px-2.5 py-2 text-left transition ${
          isRowDisabled
            ? 'cursor-not-allowed opacity-50'
            : selected
              ? theme.isDark
                ? 'cursor-pointer bg-white/12 text-white'
                : 'cursor-pointer border border-[#D6D3D1] bg-[#F3F1EC] text-[#1C1917]'
              : theme.isDark
                ? 'cursor-pointer hover:bg-white/6'
                : 'cursor-pointer hover:bg-[#FAF9F6]'
        }`}
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="truncate text-xs font-semibold">{model.name}</span>
            <span
              className={`rounded px-1.5 py-0.5 font-mono text-[9px] ${
                model.tier === 'cloud'
                  ? theme.isDark
                    ? 'bg-sky-500/15 text-sky-300'
                    : 'bg-sky-50 text-sky-800'
                  : theme.isDark
                    ? 'bg-amber-500/15 text-amber-300'
                    : 'bg-amber-50 text-amber-800'
              }`}
            >
              {model.provider}
            </span>
            <span className={`font-mono text-[10px] ${theme.mutedText}`}>
              {model.contextWindow}
            </span>
            {model.badge && (
              <span
                className={`rounded px-1.5 py-0.5 text-[9px] font-medium ${theme.pillIdle}`}
              >
                {model.badge}
              </span>
            )}
            {isUnavailableCloud && (
              <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[9px] font-medium text-rose-400">
                Server key unset
              </span>
            )}
            {isOfflineLocal && (
              <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[9px] font-medium text-rose-400">
                Offline
              </span>
            )}
          </div>
          {renderCapabilityBadges(model)}
        </div>
        <div className="shrink-0 pt-0.5">
          {selected && <Check className={`h-4 w-4 ${theme.accentText}`} />}
        </div>
      </button>
    );
  };

  return (
    <div ref={containerRef} className="relative min-w-0">
      <button
        type="button"
        aria-label="Select Cloud or Local LLM Model Profile"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className={`group inline-flex max-w-full cursor-pointer items-center gap-2 rounded-xl px-2.5 py-1.5 text-left transition ${
          open
            ? theme.isDark
              ? 'bg-white/10 text-white'
              : 'bg-[#F3F1EC] text-[#1C1917]'
            : theme.isDark
              ? 'text-[#ECECEC] hover:bg-white/8'
              : 'text-[#1C1917] hover:bg-[#F3F1EC]'
        }`}
      >
        <span
          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-lg ${
            activeModel?.tier === 'local'
              ? theme.isDark
                ? 'bg-amber-500/15 text-amber-400'
                : 'bg-amber-100 text-amber-700'
              : theme.isDark
                ? 'bg-sky-500/15 text-sky-400'
                : 'bg-sky-100 text-sky-700'
          }`}
        >
          {activeModel?.tier === 'local' ? (
            <Cpu className="h-3.5 w-3.5" />
          ) : (
            <Cloud className="h-3.5 w-3.5" />
          )}
        </span>

        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className={`truncate text-xs sm:text-sm ${theme.headingFont}`}>
              {activeModel ? activeModel.name : 'Loading models...'}
            </span>
            {activeModel && (
              <span
                className={`hidden rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide sm:inline-block ${
                  activeModel.tier === 'cloud'
                    ? theme.isDark
                      ? 'bg-sky-500/15 text-sky-300'
                      : 'bg-sky-100 text-sky-800'
                    : theme.isDark
                      ? 'bg-amber-500/15 text-amber-300'
                      : 'bg-amber-100 text-amber-800'
                }`}
              >
                {activeModel.tier === 'cloud'
                  ? 'Cloud'
                  : `${activeModel.provider} · Local`}
              </span>
            )}
            {isLocalActiveOffline && (
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
            )}
            <ChevronDown
              className={`h-3.5 w-3.5 shrink-0 opacity-60 transition-transform ${
                open ? 'rotate-180' : ''
              }`}
            />
          </div>
        </div>
      </button>

      {open && (
        <div
          className={`absolute left-0 top-full z-40 mt-2 w-[min(92vw,390px)] overflow-hidden rounded-2xl border shadow-2xl ${theme.popoverBg}`}
        >
          <div className={`border-b p-2.5 ${theme.divider}`}>
            <div
              className={`flex items-center gap-2 rounded-xl border px-2.5 py-1.5 ${
                theme.isDark ? 'border-white/10 bg-black/25' : 'border-[#E7E5E4] bg-[#FAF9F6]'
              }`}
            >
              <Search className={`h-3.5 w-3.5 shrink-0 ${theme.mutedText}`} />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter Cloud or Local models..."
                className={`w-full bg-transparent text-xs focus:outline-none ${theme.inputText}`}
              />
            </div>
          </div>

          <div className="max-h-[65vh] space-y-3 overflow-y-auto p-2.5">
            <div>
              <div className="flex items-center justify-between px-2 pb-1">
                <span
                  className={`flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}
                >
                  <Cloud className="h-3 w-3 text-sky-400" /> Cloud Runtimes
                </span>
                <span className={`text-[10px] ${theme.mutedText}`}>
                  Server-Managed
                </span>
              </div>
              <div className="space-y-1">{filteredCloud.map(renderModelRow)}</div>
            </div>

            <div className={`border-t pt-2 ${theme.divider}`}>
              <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-1.5">
                <span
                  className={`flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}
                >
                  <Cpu className="h-3 w-3 text-amber-400" /> Local Runtimes
                  {localRuntimeStatus === 'online' && (
                    <span className="inline-flex items-center gap-1 font-medium normal-case text-emerald-500">
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                      Online (30s cache)
                    </span>
                  )}
                  {localRuntimeStatus === 'probing' && (
                    <span className="inline-flex items-center gap-1 font-medium normal-case text-sky-400">
                      <RefreshCw className="h-2.5 w-2.5 animate-spin" /> Probing...
                    </span>
                  )}
                  {localRuntimeStatus === 'offline' && (
                    <span className="inline-flex items-center gap-1 font-medium normal-case text-rose-400">
                      <WifiOff className="h-2.5 w-2.5" /> Offline
                    </span>
                  )}
                </span>

                <button
                  type="button"
                  onClick={onProbeLocalRuntime}
                  disabled={localRuntimeStatus === 'probing'}
                  className={`cursor-pointer rounded px-1.5 py-0.5 text-[9px] font-medium disabled:opacity-50 ${theme.pillIdle}`}
                  title="Probe local runtime and bypass 30s cache"
                >
                  Probe
                </button>
              </div>

              {localRuntimeStatus === 'offline' && (
                <div
                  className={`mx-1 mb-2 flex items-start justify-between gap-2 rounded-xl border p-2.5 text-[11px] ${
                    theme.isDark
                      ? 'border-rose-500/25 bg-rose-500/10 text-rose-200'
                      : 'border-rose-200 bg-rose-50 text-rose-900'
                  }`}
                >
                  <div>
                    <p className="font-semibold">
                      Local runtime unreachable
                    </p>
                    <p className="mt-0.5 text-[10px] opacity-80">
                      Start Ollama/vLLM/LM Studio or select any available Cloud model above.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={onProbeLocalRuntime}
                    className={`shrink-0 cursor-pointer rounded-lg px-2 py-1 text-[10px] font-semibold ${theme.pillIdle}`}
                  >
                    Retry
                  </button>
                </div>
              )}

              {filteredLocal.length > 0 ? (
                <div className="space-y-1">{filteredLocal.map(renderModelRow)}</div>
              ) : (
                localRuntimeStatus !== 'offline' && (
                  <p className={`px-2 py-1 text-[11px] ${theme.mutedText}`}>
                    No local models matched.
                  </p>
                )
              )}
            </div>
          </div>

          <div
            className={`flex items-center justify-between border-t px-3 py-2 text-[10px] ${theme.divider} ${theme.mutedText}`}
          >
            <span className="flex items-center gap-1">
              <Sparkles className="h-3 w-3 text-emerald-400" /> Mid-thread switching enabled
            </span>
            <span>Per-turn attribution</span>
          </div>
        </div>
      )}
    </div>
  );
}
