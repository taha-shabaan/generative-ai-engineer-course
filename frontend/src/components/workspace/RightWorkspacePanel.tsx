import { Code2, FileText, Table2, X } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact, RightPanelTab } from '../../types/domain';

interface RightWorkspacePanelProps {
  theme: HubThemeTokens;
  activeTab: RightPanelTab;
  artifacts: Artifact[];
  onSelectTab: (tab: RightPanelTab) => void;
  onClose: () => void;
}

const WORKSPACE_TABS: ReadonlyArray<{
  id: RightPanelTab;
  label: string;
  icon: typeof Table2;
}> = [
  { id: 'sheets', label: '03 Sheets', icon: Table2 },
  { id: 'rag', label: '07 RAG Docs', icon: FileText },
  { id: 'code', label: '09 Code', icon: Code2 },
];

const EMPTY_TAB_COPY: Record<RightPanelTab, { title: string; description: string }> = {
  sheets: {
    title: '03 · Google Sheets Workspace',
    description:
      'Active Google Sheet rows and Guest Sandbox demo sheets appear here when generated.',
  },
  rag: {
    title: '07 · RAG Document Index',
    description: 'Indexed PDF chunks and document citations appear here for the active thread.',
  },
  code: {
    title: '09 · Code & Live Preview',
    description: 'Multi-file code outputs and live previews appear here when generated.',
  },
};

function matchesTab(artifact: Artifact, tab: RightPanelTab): boolean {
  if (tab === 'sheets') return artifact.kind === 'sheet';
  if (tab === 'rag') return artifact.kind === 'rag_doc';
  return artifact.kind === 'code' || artifact.kind === 'preview';
}

export function RightWorkspacePanel({
  theme,
  activeTab,
  artifacts,
  onSelectTab,
  onClose,
}: RightWorkspacePanelProps) {
  const tabArtifacts = artifacts.filter((artifact) => matchesTab(artifact, activeTab));
  const emptyCopy = EMPTY_TAB_COPY[activeTab];

  return (
    <aside
      aria-label="Workspace panel"
      className={`flex w-[390px] shrink-0 flex-col ${theme.panelBg}`}
    >
      <div className={`flex h-14 items-center justify-between border-b px-4 ${theme.divider}`}>
        <div className="flex items-center gap-1">
          {WORKSPACE_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id)}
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
        <button
          type="button"
          aria-label="Close right workspace panel"
          onClick={onClose}
          className={`rounded-lg p-1 ${theme.mutedText}`}
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {tabArtifacts.length === 0 ? (
          <div className={`rounded-xl p-4 text-xs ${theme.cardSurface}`}>
            <p className="font-medium">{emptyCopy.title}</p>
            <p className={`mt-1.5 ${theme.mutedText}`}>{emptyCopy.description}</p>
          </div>
        ) : (
          tabArtifacts.map((artifact) => (
            <div key={artifact.id} className={`rounded-xl p-3 text-xs ${theme.cardSurface}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold">
                  {artifact.path || artifact.title}
                </span>
                {artifact.language && (
                  <span className={`rounded px-1.5 py-0.5 text-[10px] ${theme.pillIdle}`}>
                    {artifact.language}
                  </span>
                )}
              </div>
              {artifact.kind === 'preview' ? (
                <iframe
                  title={artifact.title}
                  sandbox="allow-scripts"
                  srcDoc={artifact.content}
                  className="mt-2 h-48 w-full rounded-lg border border-white/10 bg-white"
                />
              ) : (
                <pre className="mt-2 overflow-x-auto rounded-lg bg-black/30 p-2.5 font-mono text-[11px] leading-relaxed">
                  <code>{artifact.content}</code>
                </pre>
              )}
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
