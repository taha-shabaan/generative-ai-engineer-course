// Collapsible Right-Side Workspace Panel (Sheets 03, RAG 07, Code/Preview 09)

import {
  Table,
  FileText,
  Code2,
  PanelRightClose,
  Plus,
  Upload,
  Check,
  Copy,
  Eye,
} from 'lucide-react';
import { CODE_ARTIFACTS, PROVIDER_CATALOG } from './mockData';
import { LiveComponentPreview } from './MockVisuals';
import type {
  AuthMode,
  ProviderSelection,
  RagDoc,
  RightPanelTab,
  SheetRow,
  VariantTheme,
  VectorStoreProvider,
} from './types';

interface WorkspacePanelProps {
  open: boolean;
  theme: VariantTheme;
  activeTab: RightPanelTab;
  onSelectTab: (tab: RightPanelTab) => void;
  onClose: () => void;
  sheetRows: SheetRow[];
  onSheetCellChange: (rowId: number, field: 'service' | 'monthly', value: string) => void;
  onAddSheetRow: () => void;
  authMode: AuthMode;
  sandboxUnlocked: boolean;
  ragDocs: RagDoc[];
  onToggleRagDoc: (docId: string) => void;
  onUploadMockPdf: () => void;
  ragEnabled: boolean;
  onToggleRagEnabled: () => void;
  providers: ProviderSelection;
  onChangeVectorStore: (provider: VectorStoreProvider) => void;
  codeTab: string;
  onSelectCodeTab: (id: string) => void;
  copiedCode: boolean;
  onCopyCode: () => void;
}

export function WorkspacePanel({
  open,
  theme,
  activeTab,
  onSelectTab,
  onClose,
  sheetRows,
  onSheetCellChange,
  onAddSheetRow,
  authMode,
  sandboxUnlocked,
  ragDocs,
  onToggleRagDoc,
  onUploadMockPdf,
  ragEnabled,
  onToggleRagEnabled,
  providers,
  onChangeVectorStore,
  codeTab,
  onSelectCodeTab,
  copiedCode,
  onCopyCode,
}: WorkspacePanelProps) {
  if (!open) return null;

  const activeCodeArtifact = CODE_ARTIFACTS.find((f) => f.id === codeTab) ?? CODE_ARTIFACTS[0];

  return (
    <aside
      className={`fixed xl:static inset-y-0 right-0 z-30 w-[92vw] sm:w-[400px] xl:w-[390px] flex flex-col overflow-hidden ${theme.panelBg}`}
    >
      <div className={`px-4 py-3 flex items-center justify-between border-b ${theme.divider}`}>
        <div className="flex items-center gap-1.5">
          {[
            { id: 'sheets' as const, label: '03 Sheets', icon: Table },
            { id: 'rag' as const, label: '07 RAG Docs', icon: FileText },
            { id: 'code' as const, label: '09 Code', icon: Code2 },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id)}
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
          type="button"
          onClick={onClose}
          title="Close workspace panel"
          className={`p-1.5 rounded-lg transition cursor-pointer ${theme.pillIdle}`}
        >
          <PanelRightClose className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {activeTab === 'sheets' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className={`text-sm ${theme.headingFont}`}>Q4_AI_Hub_Tracker</h3>
                <p className={`text-[11px] ${theme.mutedText}`}>
                  Click any cell to edit in memory · Agent 03
                </p>
              </div>
              <button
                type="button"
                onClick={onAddSheetRow}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 cursor-pointer ${theme.pillActive}`}
              >
                <Plus className="w-3.5 h-3.5" /> Row
              </button>
            </div>

            <div className={`rounded-xl overflow-hidden border ${theme.divider}`}>
              <table className="w-full text-xs text-left">
                <thead className={theme.isDark ? 'bg-white/5 text-neutral-300' : 'bg-[#F3F1EC] text-[#44403C]'}>
                  <tr>
                    <th className="px-2.5 py-2 font-medium">Service</th>
                    <th className="px-2.5 py-2 font-medium">Cost</th>
                    <th className="px-2.5 py-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className={`divide-y ${theme.isDark ? 'divide-white/10' : 'divide-[#E7E5E4]'}`}>
                  {sheetRows.map((row) => (
                    <tr key={row.id}>
                      <td className="p-1.5">
                        <input
                          value={row.service}
                          onChange={(e) => onSheetCellChange(row.id, 'service', e.target.value)}
                          className={`w-full bg-transparent px-1.5 py-1 rounded text-xs focus:outline-none focus:ring-1 ${
                            theme.isDark ? 'focus:ring-emerald-400' : 'focus:ring-[#1C1917]'
                          }`}
                        />
                      </td>
                      <td className="p-1.5 w-20">
                        <input
                          value={row.monthly}
                          onChange={(e) => onSheetCellChange(row.id, 'monthly', e.target.value)}
                          className={`w-full bg-transparent px-1.5 py-1 rounded text-xs font-mono focus:outline-none focus:ring-1 ${
                            theme.isDark ? 'focus:ring-emerald-400' : 'focus:ring-[#1C1917]'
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

        {activeTab === 'rag' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className={`text-sm ${theme.headingFont}`}>RAG Knowledge Base</h3>
                <p className={`text-[11px] ${theme.mutedText}`}>
                  Uploaded once via /api/rag/upload · Toggle per file
                </p>
              </div>
              <button
                type="button"
                onClick={onUploadMockPdf}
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
                    <div
                      className={`p-2 rounded-lg shrink-0 ${
                        theme.isDark ? 'bg-emerald-500/15 text-emerald-400' : 'bg-emerald-100 text-emerald-700'
                      }`}
                    >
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
                    type="button"
                    onClick={() => onToggleRagDoc(doc.id)}
                    className={`px-2.5 py-1 rounded-full text-[10px] font-semibold transition cursor-pointer shrink-0 ${
                      doc.active
                        ? 'bg-emerald-500 text-white'
                        : theme.isDark
                        ? 'bg-white/10 text-neutral-400'
                        : 'bg-[#E7E5E4] text-[#44403C]'
                    }`}
                  >
                    {doc.active ? 'Active' : 'Muted'}
                  </button>
                </div>
              ))}
            </div>

            <div className={`p-3 rounded-xl text-xs ${theme.cardSurface} space-y-2.5`}>
              <div className="flex items-center justify-between">
                <span className={theme.mutedText}>Vector Adapter (ADR 0003)</span>
                <select
                  value={providers.vectorStore}
                  onChange={(e) => onChangeVectorStore(e.target.value as VectorStoreProvider)}
                  className={`rounded-lg px-2 py-1 text-[11px] font-mono outline-none ${
                    theme.isDark
                      ? 'bg-black/40 text-emerald-300 border border-white/10'
                      : 'bg-white text-[#1C1917] border border-[#D6D3D1]'
                  }`}
                >
                  {PROVIDER_CATALOG.vectorStore.map((vs) => (
                    <option key={vs.id} value={vs.id}>
                      {vs.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-center justify-between">
                <span className={theme.mutedText}>RAG Grounding Toggle</span>
                <button
                  type="button"
                  onClick={onToggleRagEnabled}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer ${
                    ragEnabled ? 'bg-emerald-600 text-white' : theme.pillIdle
                  }`}
                >
                  {ragEnabled ? 'ON in /api/chat' : 'OFF (Click to enable)'}
                </button>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'code' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1 overflow-x-auto">
                {CODE_ARTIFACTS.map((file) => (
                  <button
                    key={file.id}
                    type="button"
                    onClick={() => onSelectCodeTab(file.id)}
                    className={`px-2.5 py-1 rounded-lg text-xs font-mono shrink-0 flex items-center gap-1 cursor-pointer ${
                      activeCodeArtifact.id === file.id ? theme.pillActive : theme.pillIdle
                    }`}
                  >
                    {file.kind === 'preview' && <Eye className="w-3 h-3" />}
                    {file.label}
                  </button>
                ))}
              </div>
              {activeCodeArtifact.kind === 'code' && (
                <button
                  type="button"
                  onClick={onCopyCode}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 shrink-0 cursor-pointer ${theme.pillIdle}`}
                >
                  {copiedCode ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedCode ? 'Copied' : 'Copy'}</span>
                </button>
              )}
            </div>

            {activeCodeArtifact.kind === 'preview' ? (
              <LiveComponentPreview theme={theme} />
            ) : (
              <div
                className={`rounded-xl overflow-hidden border ${
                  theme.isDark ? 'border-white/10 bg-[#141414]' : 'border-[#D6D3D1] bg-[#1C1917]'
                } text-neutral-100`}
              >
                <div
                  className={`px-3 py-2 border-b flex items-center justify-between text-[11px] font-mono ${
                    theme.isDark
                      ? 'bg-black/30 border-white/10 text-neutral-400'
                      : 'bg-black/25 border-white/10 text-stone-300'
                  }`}
                >
                  <span className="truncate">{activeCodeArtifact.path}</span>
                  <span className="text-emerald-400 shrink-0 ml-2">{activeCodeArtifact.language}</span>
                </div>
                <pre className="p-3.5 text-[11px] leading-relaxed font-mono overflow-x-auto text-neutral-100">
                  <code>{activeCodeArtifact.code}</code>
                </pre>
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
