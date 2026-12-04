import { useEffect, useRef, useState } from 'react';
import { fetchSheetsWorkspace, saveSheetsWorkspace } from '../api/sheets';
import { uploadRagDocument } from '../api/uploads';
import type { RagDoc, SheetRow } from '../types/domain';

export interface SheetsApiAdapter {
  fetchSheetsWorkspace: typeof fetchSheetsWorkspace;
  saveSheetsWorkspace: typeof saveSheetsWorkspace;
}

export interface WorkspaceUploadsApiAdapter {
  uploadRagDocument: typeof uploadRagDocument;
}

export interface UseWorkspacePanelOptions {
  sheetsApi?: SheetsApiAdapter;
  uploadsApi?: WorkspaceUploadsApiAdapter;
}

export interface WorkspacePanelState {
  sheetName: string;
  sheetMode: 'oauth' | 'sandbox';
  sheetRows: SheetRow[];
  isSavingSheet: boolean;
  sheetSaveStatus: 'idle' | 'saved' | 'error';
  ragDocs: RagDoc[];
  activeRagDocIds: string[];
  isUploadingRag: boolean;
  ragUploadError: string | null;
  onUploadRagPdf: (file: File) => void;
  onToggleRagDoc: (docId: string) => void;
  onSheetCellChange: (rowId: number, field: keyof Omit<SheetRow, 'id'>, value: string) => void;
  onToggleSheetRowStatus: (rowId: number) => void;
  onAddSheetRow: () => void;
  onSaveSheet: () => void;
}

const DEFAULT_SHEETS_API: SheetsApiAdapter = {
  fetchSheetsWorkspace,
  saveSheetsWorkspace,
};

const DEFAULT_UPLOADS_API: WorkspaceUploadsApiAdapter = {
  uploadRagDocument,
};

/**
 * Manages the right workspace panel state: SheetRow load/edit/save and RagDoc upload/toggle.
 */
export function useWorkspacePanel(options: UseWorkspacePanelOptions = {}): WorkspacePanelState {
  const { sheetsApi = DEFAULT_SHEETS_API, uploadsApi = DEFAULT_UPLOADS_API } = options;

  const [sheetName, setSheetName] = useState('Q4_AI_Hub_Tracker');
  const [sheetMode, setSheetMode] = useState<'oauth' | 'sandbox'>('sandbox');
  const [sheetRows, setSheetRows] = useState<SheetRow[]>([]);
  const [isSavingSheet, setIsSavingSheet] = useState(false);
  const [sheetSaveStatus, setSheetSaveStatus] = useState<'idle' | 'saved' | 'error'>('idle');
  const sheetRowsRef = useRef<SheetRow[]>([]);

  const [ragDocs, setRagDocs] = useState<RagDoc[]>([]);
  const [isUploadingRag, setIsUploadingRag] = useState(false);
  const [ragUploadError, setRagUploadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    sheetsApi
      .fetchSheetsWorkspace()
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

    return () => {
      cancelled = true;
    };
  }, [sheetsApi]);

  const onUploadRagPdf = (file: File) => {
    setIsUploadingRag(true);
    setRagUploadError(null);
    void uploadsApi
      .uploadRagDocument(file)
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
            s3_key: dto.s3_key,
            s3_uri: dto.s3_uri,
            url: dto.url,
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
  };

  const onToggleRagDoc = (docId: string) => {
    setRagDocs((prev) =>
      prev.map((doc) => (doc.id === docId ? { ...doc, active: !doc.active } : doc)),
    );
  };

  const onSheetCellChange = (
    rowId: number,
    field: keyof Omit<SheetRow, 'id'>,
    value: string,
  ) => {
    setSheetSaveStatus('idle');
    const next = sheetRowsRef.current.map((row) =>
      row.id === rowId ? { ...row, [field]: value } : row,
    );
    sheetRowsRef.current = next;
    setSheetRows(next);
  };

  const onToggleSheetRowStatus = (rowId: number) => {
    setSheetSaveStatus('idle');
    const next: SheetRow[] = sheetRowsRef.current.map((row) =>
      row.id === rowId
        ? { ...row, status: row.status === 'Active' ? 'Review' : 'Active' }
        : row,
    );
    sheetRowsRef.current = next;
    setSheetRows(next);
  };

  const onAddSheetRow = () => {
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
  };

  const onSaveSheet = () => {
    setIsSavingSheet(true);
    setSheetSaveStatus('idle');
    void sheetsApi
      .saveSheetsWorkspace(sheetName, sheetRowsRef.current)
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
  };

  const activeRagDocIds = ragDocs.filter((doc) => doc.active).map((doc) => doc.id);

  return {
    sheetName,
    sheetMode,
    sheetRows,
    isSavingSheet,
    sheetSaveStatus,
    ragDocs,
    activeRagDocIds,
    isUploadingRag,
    ragUploadError,
    onUploadRagPdf,
    onToggleRagDoc,
    onSheetCellChange,
    onToggleSheetRowStatus,
    onAddSheetRow,
    onSaveSheet,
  };
}
