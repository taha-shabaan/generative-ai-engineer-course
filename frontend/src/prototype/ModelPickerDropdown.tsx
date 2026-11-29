// Top-Left Slate Header Cloud/Local Model Picker Dropdown

import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Cloud,
  Cpu,
  RefreshCw,
  Search,
  Sparkles,
  WifiOff,
  Wrench,
  Eye,
  Zap,
  Brain,
} from 'lucide-react';
import type {
  LocalRuntimeStatus,
  ModelProfile,
  SpecializedAgent,
  VariantTheme,
} from './types';

export function getCompatibilityIssue(
  model: ModelProfile,
  agent: SpecializedAgent | null,
  hasPendingFoodPhoto: boolean
): string | null {
  if (!agent) return null;
  if ((agent.requiresVision || hasPendingFoodPhoto) && !model.capabilities.vision) {
    return `${agent.shortName} requires Vision`;
  }
  if (agent.requiresTools && !model.capabilities.tools) {
    return `${agent.shortName} requires Tool Calling`;
  }
  return null;
}

interface ModelPickerDropdownProps {
  theme: VariantTheme;
  models: ModelProfile[];
  activeModel: ModelProfile;
  activeAgentObj: SpecializedAgent | null;
  hasPendingFoodPhoto: boolean;
  localRuntimeStatus: LocalRuntimeStatus;
  onSelectModel: (modelId: string) => void;
  onProbeLocalRuntime: () => void;
  onToggleLocalOffline: () => void;
}

export function ModelPickerDropdown({
  theme,
  models,
  activeModel,
  activeAgentObj,
  hasPendingFoodPhoto,
  localRuntimeStatus,
  onSelectModel,
  onProbeLocalRuntime,
  onToggleLocalOffline,
}: ModelPickerDropdownProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    if (open) document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [open]);

  const activeIssue = getCompatibilityIssue(activeModel, activeAgentObj, hasPendingFoodPhoto);
  const isLocalActiveOffline = activeModel.tier === 'local' && localRuntimeStatus === 'offline';

  const filteredModels = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return models;
    return models.filter(
      (m) =>
        m.label.toLowerCase().includes(q) ||
        m.provider.toLowerCase().includes(q) ||
        m.tier.toLowerCase().includes(q)
    );
  }, [models, query]);

  const cloudModels = filteredModels.filter((m) => m.tier === 'cloud');
  const localModels = filteredModels.filter((m) => m.tier === 'local');

  const renderCapabilityBadges = (model: ModelProfile) => (
    <div className="flex flex-wrap items-center gap-1 mt-1">
      {model.capabilities.tools && (
        <span
          className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-medium ${
            theme.isDark ? 'bg-white/8 text-neutral-300' : 'bg-[#F3F1EC] text-[#44403C]'
          }`}
        >
          <Wrench className="w-2.5 h-2.5" /> Tools
        </span>
      )}
      {model.capabilities.vision && (
        <span
          className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-medium ${
            theme.isDark ? 'bg-sky-500/15 text-sky-300' : 'bg-sky-50 text-sky-700 border border-sky-200/70'
          }`}
        >
          <Eye className="w-2.5 h-2.5" /> Vision
        </span>
      )}
      {model.capabilities.fast && (
        <span
          className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-medium ${
            theme.isDark ? 'bg-emerald-500/15 text-emerald-300' : 'bg-emerald-50 text-emerald-700 border border-emerald-200/70'
          }`}
        >
          <Zap className="w-2.5 h-2.5" /> Fast
        </span>
      )}
      {model.capabilities.reasoning && (
        <span
          className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[9px] font-medium ${
            theme.isDark ? 'bg-violet-500/15 text-violet-300' : 'bg-violet-50 text-violet-700 border border-violet-200/70'
          }`}
        >
          <Brain className="w-2.5 h-2.5" /> Reasoning
        </span>
      )}
    </div>
  );

  const renderModelRow = (model: ModelProfile) => {
    const selected = model.id === activeModel.id;
    const isOfflineLocal = model.tier === 'local' && localRuntimeStatus === 'offline';
    const isUnavailableCloud = model.tier === 'cloud' && model.available === false;
    const isRowDisabled = isOfflineLocal || isUnavailableCloud;
    const compatIssue = getCompatibilityIssue(model, activeAgentObj, hasPendingFoodPhoto);

    return (
      <button
        key={model.id}
        type="button"
        disabled={isRowDisabled}
        onClick={() => {
          onSelectModel(model.id);
          setOpen(false);
        }}
        className={`w-full text-left px-2.5 py-2 rounded-xl transition flex items-start justify-between gap-2 ${
          isRowDisabled
            ? 'opacity-45 cursor-not-allowed'
            : selected
            ? theme.isDark
              ? 'bg-white/12 text-white cursor-pointer'
              : 'bg-[#F3F1EC] text-[#1C1917] border border-[#D6D3D1] cursor-pointer'
            : theme.isDark
            ? 'hover:bg-white/6 cursor-pointer'
            : 'hover:bg-[#FAF9F6] cursor-pointer'
        }`}
      >
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-xs font-semibold truncate">{model.label}</span>
            <span
              className={`px-1.5 py-0.5 rounded text-[9px] font-mono ${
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
            <span className={`text-[10px] font-mono ${theme.mutedText}`}>{model.latencyHint}</span>
            {isUnavailableCloud && (
              <span className="px-1.5 py-0.5 rounded text-[9px] font-medium bg-rose-500/15 text-rose-400">
                Server key unset
              </span>
            )}
          </div>
          <p className={`text-[10px] mt-0.5 line-clamp-1 ${theme.mutedText}`}>{model.description}</p>
          <div className="flex items-center justify-between gap-2 flex-wrap">
            {renderCapabilityBadges(model)}
            {compatIssue && !isRowDisabled && (
              <span
                className={`mt-1 inline-flex items-center gap-0.5 text-[9px] font-medium px-1.5 py-0.5 rounded ${
                  theme.isDark ? 'bg-amber-500/15 text-amber-300' : 'bg-amber-50 text-amber-800 border border-amber-200'
                }`}
              >
                <AlertTriangle className="w-2.5 h-2.5" /> {compatIssue}
              </span>
            )}
          </div>
        </div>
        <div className="pt-0.5 shrink-0">
          {selected && <Check className={`w-4 h-4 ${theme.accentText}`} />}
        </div>
      </button>
    );
  };

  return (
    <div ref={containerRef} className="relative min-w-0">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        title="Select Cloud or Local LLM Model Profile"
        className={`group inline-flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-left transition cursor-pointer max-w-full ${
          open
            ? theme.isDark
              ? 'bg-white/10 text-white'
              : 'bg-[#F3F1EC] text-[#1C1917]'
            : theme.isDark
            ? 'hover:bg-white/8 text-[#ECECEC]'
            : 'hover:bg-[#F3F1EC] text-[#1C1917]'
        }`}
      >
        <span
          className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 ${
            activeModel.tier === 'cloud'
              ? theme.isDark
                ? 'bg-sky-500/15 text-sky-400'
                : 'bg-sky-100 text-sky-700'
              : theme.isDark
              ? 'bg-amber-500/15 text-amber-400'
              : 'bg-amber-100 text-amber-700'
          }`}
        >
          {activeModel.tier === 'cloud' ? <Cloud className="w-3.5 h-3.5" /> : <Cpu className="w-3.5 h-3.5" />}
        </span>

        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className={`text-xs sm:text-sm truncate ${theme.headingFont}`}>{activeModel.label}</span>
            <span
              className={`hidden sm:inline-block px-1.5 py-0.5 rounded text-[9px] font-semibold uppercase tracking-wide ${
                activeModel.tier === 'cloud'
                  ? theme.isDark
                    ? 'bg-sky-500/15 text-sky-300'
                    : 'bg-sky-100 text-sky-800'
                  : theme.isDark
                  ? 'bg-amber-500/15 text-amber-300'
                  : 'bg-amber-100 text-amber-800'
              }`}
            >
              {activeModel.tier === 'cloud' ? 'Cloud' : `${activeModel.provider} · Local`}
            </span>
            {(activeIssue || isLocalActiveOffline) && (
              <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0" />
            )}
            <ChevronDown
              className={`w-3.5 h-3.5 shrink-0 opacity-60 transition-transform ${open ? 'rotate-180' : ''}`}
            />
          </div>
        </div>
      </button>

      {open && (
        <div
          className={`absolute left-0 top-full mt-2 z-40 w-[min(92vw,390px)] rounded-2xl border shadow-2xl overflow-hidden ${theme.popoverBg}`}
        >
          <div className={`p-2.5 border-b ${theme.divider}`}>
            <div
              className={`flex items-center gap-2 px-2.5 py-1.5 rounded-xl border ${
                theme.isDark ? 'bg-black/25 border-white/10' : 'bg-[#FAF9F6] border-[#E7E5E4]'
              }`}
            >
              <Search className={`w-3.5 h-3.5 shrink-0 ${theme.mutedText}`} />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter Cloud or Local models..."
                className={`w-full bg-transparent text-xs focus:outline-none ${theme.inputText}`}
              />
            </div>
          </div>

          <div className="max-h-[65vh] overflow-y-auto p-2.5 space-y-3">
            {/* Cloud Models Group */}
            <div>
              <div className="px-2 pb-1 flex items-center justify-between">
                <span className={`text-[10px] font-semibold uppercase tracking-wider flex items-center gap-1 ${theme.mutedText}`}>
                  <Cloud className="w-3 h-3 text-sky-400" /> Cloud Runtimes
                </span>
                <span className={`text-[10px] ${theme.mutedText}`}>Server-Managed · Ready</span>
              </div>
              <div className="space-y-1">{cloudModels.map(renderModelRow)}</div>
            </div>

            {/* Local Models Group */}
            <div className={`pt-2 border-t ${theme.divider}`}>
              <div className="px-2 pb-1.5 flex items-center justify-between gap-2 flex-wrap">
                <span className={`text-[10px] font-semibold uppercase tracking-wider flex items-center gap-1.5 ${theme.mutedText}`}>
                  <Cpu className="w-3 h-3 text-amber-400" /> Local Runtimes
                  {localRuntimeStatus === 'online' && (
                    <span className="inline-flex items-center gap-1 text-emerald-500 normal-case font-medium">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                      Online (30s cache)
                    </span>
                  )}
                  {localRuntimeStatus === 'probing' && (
                    <span className="inline-flex items-center gap-1 text-sky-400 normal-case font-medium">
                      <RefreshCw className="w-2.5 h-2.5 animate-spin" /> Probing /api/models...
                    </span>
                  )}
                  {localRuntimeStatus === 'offline' && (
                    <span className="inline-flex items-center gap-1 text-rose-400 normal-case font-medium">
                      <WifiOff className="w-2.5 h-2.5" /> Offline
                    </span>
                  )}
                </span>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={onProbeLocalRuntime}
                    className={`px-1.5 py-0.5 rounded text-[9px] font-medium cursor-pointer ${theme.pillIdle}`}
                    title="Simulate probing GET /api/models?refresh=true"
                  >
                    Probe
                  </button>
                  <button
                    type="button"
                    onClick={onToggleLocalOffline}
                    className={`px-1.5 py-0.5 rounded text-[9px] font-medium cursor-pointer ${theme.pillIdle}`}
                    title="Simulate Ollama/vLLM offline state"
                  >
                    {localRuntimeStatus === 'offline' ? 'Go Online' : 'Sim Offline'}
                  </button>
                </div>
              </div>

              {localRuntimeStatus === 'offline' && (
                <div
                  className={`mx-1 mb-2 p-2.5 rounded-xl text-[11px] border flex items-start justify-between gap-2 ${
                    theme.isDark
                      ? 'bg-rose-500/10 border-rose-500/25 text-rose-200'
                      : 'bg-rose-50 border-rose-200 text-rose-900'
                  }`}
                >
                  <div>
                    <p className="font-semibold">Local runtime unreachable (`ENV_LOCAL_LLM_BASE_URL`)</p>
                    <p className="text-[10px] opacity-80 mt-0.5">
                      Start Ollama/vLLM or pick any Cloud model above to continue immediately.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={onProbeLocalRuntime}
                    className={`px-2 py-1 rounded-lg text-[10px] font-semibold shrink-0 cursor-pointer ${theme.pillIdle}`}
                  >
                    Retry
                  </button>
                </div>
              )}

              <div className="space-y-1">{localModels.map(renderModelRow)}</div>
            </div>
          </div>

          <div className={`px-3 py-2 border-t text-[10px] flex items-center justify-between ${theme.divider} ${theme.mutedText}`}>
            <span className="flex items-center gap-1">
              <Sparkles className="w-3 h-3 text-emerald-400" /> Mid-thread switching enabled
            </span>
            <span>Per-turn model attribution</span>
          </div>
        </div>
      )}
    </div>
  );
}
