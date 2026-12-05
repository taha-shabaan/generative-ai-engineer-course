import { useEffect, useRef, useState } from 'react';
import { enqueueBulkEmailReport } from '../api/email';
import { fetchSheetsWorkspace, saveSheetsWorkspace } from '../api/sheets';
import { uploadRagDocument } from '../api/uploads';
import type { BulkEmailReportResult, RagDoc, SheetRow } from '../types/domain';

export interface SheetsApiAdapter {
  fetchSheetsWorkspace: typeof fetchSheetsWorkspace;
  saveSheetsWorkspace: typeof saveSheetsWorkspace;
}

export interface WorkspaceUploadsApiAdapter {
  uploadRagDocument: typeof uploadRagDocument;
}

export interface WorkspaceEmailApiAdapter {
  enqueueBulkEmailReport: typeof enqueueBulkEmailReport;
}

export interface UseWorkspacePanelOptions {
  sheetsApi?: SheetsApiAdapter;
  uploadsApi?: WorkspaceUploadsApiAdapter;
  emailApi?: WorkspaceEmailApiAdapter;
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
  ragUploadProgress: { stage: string; percent: number } | null;
  ragUploadError: string | null;
  isSendingBulkEmail: boolean;
  bulkEmailProgress: { stage: string; percent: number } | null;
  bulkEmailResult: BulkEmailReportResult | null;
  bulkEmailError: string | null;
  onUploadRagPdf: (file: File) => void;
  onSendBulkEmailReport: (params: { recipients: string[]; subject: string; body: string }) => void;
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

const DEFAULT_EMAIL_API: WorkspaceEmailApiAdapter = {
  enqueueBulkEmailReport,
};

/**
 * Manages the right workspace panel state: SheetRow load/edit/save and RagDoc upload/toggle.
 */
export function useWorkspacePanel(options: UseWorkspacePanelOptions = {}): WorkspacePanelState {
  const {
    sheetsApi = DEFAULT_SHEETS_API,
    uploadsApi = DEFAULT_UPLOADS_API,
    emailApi = DEFAULT_EMAIL_API,
  } = options;

  const [sheetName, setSheetName] = useState('Q4_AI_Hub_Tracker');
  const [sheetMode, setSheetMode] = useState<'oauth' | 'sandbox'>('sandbox');
  const [sheetRows, setSheetRows] = useState<SheetRow[]>([]);
  const [isSavingSheet, setIsSavingSheet] = useState(false);
  const [sheetSaveStatus, setSheetSaveStatus] = useState<'idle' | 'saved' | 'error'>('idle');
  const sheetRowsRef = useRef<SheetRow[]>([]);

  const [ragDocs, setRagDocs] = useState<RagDoc[]>([]);
  const [isUploadingRag, setIsUploadingRag] = useState(false);
  const [ragUploadProgress, setRagUploadProgress] = useState<{ stage: string; percent: number } | null>(null);
  const [ragUploadError, setRagUploadError] = useState<string | null>(null);
  const [isSendingBulkEmail, setIsSendingBulkEmail] = useState(false);
  const [bulkEmailProgress, setBulkEmailProgress] = useState<{ stage: string; percent: number } | null>(null);
  const [bulkEmailResult, setBulkEmailResult] = useState<BulkEmailReportResult | null>(null);
  const [bulkEmailError, setBulkEmailError] = useState<string | null>(null);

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
    setRagUploadProgress({ stage: 'uploading', percent: 0 });
    setRagUploadError(null);
    void uploadsApi
      .uploadRagDocument(file, {
        onProgress: (run) => {
          const stage = typeof run.progress?.stage === 'string' ? run.progress.stage : run.status;
          const percent = typeof run.progress?.percent === 'number' ? run.progress.percent : 0;
          setRagUploadProgress({ stage, percent });
        },
      })
      .then((doc) => {
        setRagDocs((prev) => [{ ...doc, active: true }, ...prev]);
      })
      .catch((err) => {
        setRagUploadError(err instanceof Error ? err.message : 'PDF upload failed');
      })
      .finally(() => {
        setIsUploadingRag(false);
        setRagUploadProgress(null);
      });
  };

  const onSendBulkEmailReport = (params: { recipients: string[]; subject: string; body: string }) => {
    setIsSendingBulkEmail(true);
    setBulkEmailProgress({ stage: 'queued', percent: 0 });
    setBulkEmailError(null);
    void emailApi
      .enqueueBulkEmailReport(params, {
        onProgress: (run) => {
          const stage = typeof run.progress?.stage === 'string' ? run.progress.stage : run.status;
          const percent = typeof run.progress?.percent === 'number' ? run.progress.percent : 0;
          setBulkEmailProgress({ stage, percent });
        },
      })
      .then((result) => {
        setBulkEmailResult(result);
      })
      .catch((err) => {
        setBulkEmailError(err instanceof Error ? err.message : 'Bulk email report failed');
      })
      .finally(() => {
        setIsSendingBulkEmail(false);
        setBulkEmailProgress(null);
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
    ragUploadProgress,
    ragUploadError,
    isSendingBulkEmail,
    bulkEmailProgress,
    bulkEmailResult,
    bulkEmailError,
    onUploadRagPdf,
    onSendBulkEmailReport,
    onToggleRagDoc,
    onSheetCellChange,
    onToggleSheetRowStatus,
    onAddSheetRow,
    onSaveSheet,
  };
}
