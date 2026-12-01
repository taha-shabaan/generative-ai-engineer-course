import { Code2, FileText, Table2, X } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact, AuthMode, RagDoc, RightPanelTab, SheetRow } from '../../types/domain';
import { CodeArtifactsTab } from './CodeArtifactsTab';
import { RagDocsTab } from './RagDocsTab';
import { SheetsTab } from './SheetsTab';

interface RightWorkspacePanelProps {
  theme: HubThemeTokens;
  activeTab: RightPanelTab;
  artifacts: Artifact[];
  authMode: AuthMode;
  sheetName: string;
  sheetMode: 'oauth' | 'sandbox';
  sheetRows: SheetRow[];
  isSavingSheet: boolean;
  sheetSaveStatus: 'idle' | 'saved' | 'error';
  ragDocs: RagDoc[];
  isUploadingRag: boolean;
  ragUploadError: string | null;
  onUploadRagPdf: (file: File) => void;
  onToggleRagDoc: (docId: string) => void;
  onSheetCellChange: (
    rowId: number,
    field: 'service' | 'category' | 'monthly',
    value: string,
  ) => void;
  onToggleSheetRowStatus: (rowId: number) => void;
  onAddSheetRow: () => void;
  onSaveSheet: () => void;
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

function matchesTab(artifact: Artifact, tab: RightPanelTab): boolean {
  if (tab === 'sheets') return artifact.kind === 'sheet';
  if (tab === 'rag') return artifact.kind === 'rag_doc';
  return artifact.kind === 'code' || artifact.kind === 'preview';
}

export function RightWorkspacePanel({
  theme,
  activeTab,
  artifacts,
  authMode,
  sheetName,
  sheetMode,
  sheetRows,
  isSavingSheet,
  sheetSaveStatus,
  ragDocs,
  isUploadingRag,
  ragUploadError,
  onUploadRagPdf,
  onToggleRagDoc,
  onSheetCellChange,
  onToggleSheetRowStatus,
  onAddSheetRow,
  onSaveSheet,
  onSelectTab,
  onClose,
}: RightWorkspacePanelProps) {
  const tabArtifacts = artifacts.filter((artifact) => matchesTab(artifact, activeTab));

  return (
    <aside
      aria-label="Workspace panel"
      className={`fixed inset-y-0 right-0 z-40 flex w-full max-w-[390px] shrink-0 flex-col xl:static xl:w-[390px] ${theme.panelBg}`}
    >
      <div className={`flex h-14 items-center justify-between gap-2 border-b px-3 sm:px-4 ${theme.divider}`}>
        <div className="flex min-w-0 items-center gap-1 overflow-x-auto">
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
        {activeTab === 'sheets' ? (
          <SheetsTab
            theme={theme}
            sheetName={sheetName}
            sheetMode={sheetMode}
            authMode={authMode}
            rows={sheetRows}
            isSaving={isSavingSheet}
            saveStatus={sheetSaveStatus}
            artifacts={tabArtifacts}
            onCellChange={onSheetCellChange}
            onToggleRowStatus={onToggleSheetRowStatus}
            onAddRow={onAddSheetRow}
            onSave={onSaveSheet}
          />
        ) : activeTab === 'rag' ? (
          <RagDocsTab
            theme={theme}
            docs={ragDocs}
            isUploading={isUploadingRag}
            uploadError={ragUploadError}
            artifacts={tabArtifacts}
            onUploadPdf={onUploadRagPdf}
            onToggleDoc={onToggleRagDoc}
          />
        ) : (
          <CodeArtifactsTab theme={theme} artifacts={tabArtifacts} />
        )}
      </div>
    </aside>
  );
}
