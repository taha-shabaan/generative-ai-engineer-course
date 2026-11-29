// Dev-only State & API Contract Inspector Overlay (Multi-Model & Per-User History)

import { Eye, X } from 'lucide-react';
import { MODEL_CATALOG, PROVIDER_CATALOG } from './mockData';
import type {
  AgentId,
  AuthMode,
  ComposerToggles,
  ImageVisionProvider,
  LocalRuntimeStatus,
  ProviderSelection,
  RightPanelTab,
  ThemeMode,
  VariantTheme,
  VectorStoreProvider,
} from './types';

interface StateInspectorModalProps {
  open: boolean;
  onClose: () => void;
  theme: VariantTheme;
  themeMode: ThemeMode;
  activeAgent: AgentId;
  activeThreadId: string;
  activeThreadTitle: string;
  localRuntimeStatus: LocalRuntimeStatus;
  mergedGuestCount: number;
  toggles: ComposerToggles;
  authMode: AuthMode;
  freeRemaining: number;
  sandboxUnlocked: boolean;
  rightPanelOpen: boolean;
  rightPanelTab: RightPanelTab;
  threadCount: number;
  totalMessages: number;
  currentThreadMessages: number;
  liveBackendPayload: Record<string, unknown>;
  providers: ProviderSelection;
  onChangeProviders: (next: ProviderSelection) => void;
}

export function StateInspectorModal({
  open,
  onClose,
  theme,
  themeMode,
  activeAgent,
  activeThreadId,
  activeThreadTitle,
  localRuntimeStatus,
  mergedGuestCount,
  toggles,
  authMode,
  freeRemaining,
  sandboxUnlocked,
  rightPanelOpen,
  rightPanelTab,
  threadCount,
  totalMessages,
  currentThreadMessages,
  liveBackendPayload,
  providers,
  onChangeProviders,
}: StateInspectorModalProps) {
  if (!open || !import.meta.env.DEV) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-3 bg-black/50 backdrop-blur-xs">
      <div
        className={`w-full max-w-4xl rounded-2xl border shadow-2xl overflow-hidden ${
          theme.isDark
            ? 'bg-[#171717] border-white/15 text-[#ECECEC]'
            : 'bg-white border-[#D6D3D1] text-[#1C1917]'
        }`}
      >
        <div
          className={`px-4 py-3 border-b flex items-center justify-between gap-2 flex-wrap ${theme.divider} ${
            theme.isDark ? 'bg-[#212121]' : 'bg-[#F3F1EC]'
          }`}
        >
          <div className="flex items-center gap-2 text-xs font-mono">
            <Eye className={`w-3.5 h-3.5 ${theme.accentText}`} />
            <span className="font-semibold">LIVE UI STATE & DJANGO DRF /api/chat + /api/models + /api/threads</span>
          </div>

          <div className="flex items-center gap-1.5 text-[10px] font-mono flex-wrap">
            <select
              value={providers.llm}
              onChange={(e) => onChangeProviders({ ...providers, llm: e.target.value })}
              className={`rounded px-1.5 py-1 border outline-none ${
                theme.isDark ? 'bg-[#2F2F2F] border-white/10 text-neutral-100' : 'bg-white border-[#D6D3D1] text-[#1C1917]'
              }`}
              title="Model Profile (Cloud & Local)"
            >
              {MODEL_CATALOG.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.tier.toUpperCase()}: {m.label}
                </option>
              ))}
            </select>
            <select
              value={providers.vectorStore}
              onChange={(e) =>
                onChangeProviders({ ...providers, vectorStore: e.target.value as VectorStoreProvider })
              }
              className={`rounded px-1.5 py-1 border outline-none ${
                theme.isDark ? 'bg-[#2F2F2F] border-white/10 text-neutral-100' : 'bg-white border-[#D6D3D1] text-[#1C1917]'
              }`}
              title="Vector Store Factory (ADR 0003)"
            >
              {PROVIDER_CATALOG.vectorStore.map((p) => (
                <option key={p.id} value={p.id}>
                  VEC: {p.label}
                </option>
              ))}
            </select>
            <select
              value={providers.visionImage}
              onChange={(e) =>
                onChangeProviders({ ...providers, visionImage: e.target.value as ImageVisionProvider })
              }
              className={`rounded px-1.5 py-1 border outline-none ${
                theme.isDark ? 'bg-[#2F2F2F] border-white/10 text-neutral-100' : 'bg-white border-[#D6D3D1] text-[#1C1917]'
              }`}
              title="Vision/Image Factory (ADR 0005)"
            >
              {PROVIDER_CATALOG.visionImage.map((p) => (
                <option key={p.id} value={p.id}>
                  IMG: {p.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={onClose}
              className={`p-1.5 rounded-lg cursor-pointer ${theme.pillIdle}`}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[65vh] overflow-y-auto text-[11px] font-mono">
          <div className="space-y-2">
            <div className={`text-[10px] uppercase tracking-wider ${theme.mutedText}`}>Surfaced React State</div>
            <pre
              className={`p-3 rounded-xl border overflow-x-auto leading-relaxed ${
                theme.isDark
                  ? 'bg-[#212121] border-white/10 text-emerald-300'
                  : 'bg-[#FAF9F6] border-[#E7E5E4] text-emerald-800'
              }`}
            >
              {JSON.stringify(
                {
                  layout: 'Slate (ChatGPT 3-Column)',
                  theme: themeMode === 'dark' ? 'dark (Slate)' : 'light (Editorial)',
                  visitorIdentity:
                    authMode === 'oauth'
                      ? 'usr_taha_google (OAuth)'
                      : `hub_visitor_id=vis_9f2a4c10 (${freeRemaining}/15 turns · ${threadCount}/5 threads)`,
                  mergedGuestThreads: mergedGuestCount,
                  activeThread: { id: activeThreadId, title: activeThreadTitle, agent: activeAgent },
                  modelRuntime: { selectedModelId: providers.llm, localRuntimeStatus },
                  toggles,
                  providers,
                  sandboxUnlocked,
                  rightPanel: { open: rightPanelOpen, activeTab: rightPanelTab },
                  visibleThreads: threadCount,
                  totalMessagesVisible: totalMessages,
                  activeThreadMessages: currentThreadMessages,
                },
                null,
                2
              )}
            </pre>
          </div>

          <div className="space-y-2">
            <div className={`text-[10px] uppercase tracking-wider ${theme.mutedText}`}>Next Django DRF Request Contract</div>
            <pre
              className={`p-3 rounded-xl border overflow-x-auto leading-relaxed ${
                theme.isDark
                  ? 'bg-[#212121] border-white/10 text-sky-300'
                  : 'bg-[#FAF9F6] border-[#E7E5E4] text-stone-800'
              }`}
            >
              {JSON.stringify(liveBackendPayload, null, 2)}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
