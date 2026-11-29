import { Check, Plus, Save } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact, AuthMode, SheetRow } from '../../types/domain';

interface SheetsTabProps {
  theme: HubThemeTokens;
  sheetName: string;
  sheetMode: 'oauth' | 'sandbox';
  authMode: AuthMode;
  rows: SheetRow[];
  isSaving: boolean;
  saveStatus: 'idle' | 'saved' | 'error';
  artifacts: Artifact[];
  onCellChange: (rowId: number, field: 'service' | 'category' | 'monthly', value: string) => void;
  onToggleRowStatus: (rowId: number) => void;
  onAddRow: () => void;
  onSave: () => void;
}

export function SheetsTab({
  theme,
  sheetName,
  sheetMode,
  authMode,
  rows,
  isSaving,
  saveStatus,
  artifacts,
  onCellChange,
  onToggleRowStatus,
  onAddRow,
  onSave,
}: SheetsTabProps) {
  const modeLabel =
    authMode === 'oauth' || sheetMode === 'oauth'
      ? 'Private Google Drive'
      : 'Demo Sandbox Sheet';

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className={`truncate text-sm ${theme.headingFont}`}>
            {sheetName || 'Q4_AI_Hub_Tracker'}
          </h3>
          <p className={`text-[11px] ${theme.mutedText}`}>
            Edit cells directly · Agent 03
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            aria-label="Add sheet row"
            onClick={onAddRow}
            className={`flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium ${theme.pillIdle}`}
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Row</span>
          </button>
          <button
            type="button"
            aria-label="Save sheet"
            disabled={isSaving}
            onClick={onSave}
            className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium disabled:opacity-50 ${theme.pillActive}`}
          >
            {saveStatus === 'saved' ? (
              <Check className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            <span>{isSaving ? 'Saving…' : saveStatus === 'saved' ? 'Saved' : 'Save'}</span>
          </button>
        </div>
      </div>

      {rows.length === 0 ? (
        <div className={`rounded-xl p-4 text-xs ${theme.cardSurface}`}>
          <p className="font-medium">03 · Google Sheets Workspace</p>
          <p className={`mt-1.5 ${theme.mutedText}`}>
            Active Google Sheet rows and Guest Sandbox demo sheets appear here. Click + Row to add
            an entry.
          </p>
        </div>
      ) : (
        <div className={`overflow-hidden rounded-xl border ${theme.divider}`}>
          <table className="w-full text-left text-xs">
            <thead className="bg-black/10 text-[11px] font-medium">
              <tr>
                <th className="px-2.5 py-2">Service</th>
                <th className="px-2.5 py-2">Cost</th>
                <th className="px-2.5 py-2">Status</th>
              </tr>
            </thead>
            <tbody className={`divide-y ${theme.divider}`}>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td className="p-1.5">
                    <input
                      aria-label={`Service row ${row.id}`}
                      value={row.service}
                      onChange={(e) => onCellChange(row.id, 'service', e.target.value)}
                      className="w-full rounded bg-transparent px-1.5 py-1 text-xs outline-none focus:ring-1 focus:ring-emerald-400"
                    />
                  </td>
                  <td className="w-20 p-1.5">
                    <input
                      aria-label={`Cost row ${row.id}`}
                      value={row.monthly}
                      onChange={(e) => onCellChange(row.id, 'monthly', e.target.value)}
                      className="w-full rounded bg-transparent px-1.5 py-1 font-mono text-xs outline-none focus:ring-1 focus:ring-emerald-400"
                    />
                  </td>
                  <td className="w-20 p-1.5">
                    <button
                      type="button"
                      onClick={() => onToggleRowStatus(row.id)}
                      className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        row.status === 'Active'
                          ? 'bg-emerald-500/20 text-emerald-300'
                          : 'bg-amber-500/20 text-amber-300'
                      }`}
                    >
                      {row.status}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className={`flex items-center justify-between rounded-xl p-3 text-xs ${theme.cardSurface}`}>
        <span className={theme.mutedText}>OAuth Sync Mode</span>
        <span className="font-mono font-medium">{modeLabel}</span>
      </div>

      {artifacts.map((artifact) => (
        <div key={artifact.id} className={`rounded-xl p-3 text-xs ${theme.cardSurface}`}>
          <p className="font-mono font-semibold">{artifact.path || artifact.title}</p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-black/30 p-2.5 font-mono text-[11px] leading-relaxed">
            <code>{artifact.content}</code>
          </pre>
        </div>
      ))}
    </div>
  );
}
