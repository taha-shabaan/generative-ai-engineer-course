import { useRef } from 'react';
import { FileText, Upload } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact, RagDoc } from '../../types/domain';

interface RagDocsTabProps {
  theme: HubThemeTokens;
  docs: RagDoc[];
  isUploading: boolean;
  uploadError: string | null;
  artifacts: Artifact[];
  onUploadPdf: (file: File) => void;
  onToggleDoc: (docId: string) => void;
}

export function RagDocsTab({
  theme,
  docs,
  isUploading,
  uploadError,
  artifacts,
  onUploadPdf,
  onToggleDoc,
}: RagDocsTabProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className={`truncate text-sm ${theme.headingFont}`}>07 · RAG Document Index</h3>
          <p className={`text-[11px] ${theme.mutedText}`}>
            Upload PDFs via /api/rag/upload · Toggle per file
          </p>
        </div>
        <div>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            aria-label="Upload RAG PDF"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                onUploadPdf(file);
                e.target.value = '';
              }
            }}
          />
          <button
            type="button"
            disabled={isUploading}
            onClick={() => fileInputRef.current?.click()}
            className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium disabled:opacity-50 ${theme.pillActive}`}
          >
            <Upload className="h-3.5 w-3.5" />
            <span>{isUploading ? 'Indexing…' : 'Add PDF'}</span>
          </button>
        </div>
      </div>

      {uploadError && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300">
          {uploadError}
        </div>
      )}

      {docs.length === 0 ? (
        <div className={`rounded-xl p-4 text-xs ${theme.cardSurface}`}>
          <p className="font-medium">No PDFs indexed yet</p>
          <p className={`mt-1.5 ${theme.mutedText}`}>
            Upload a PDF to index chunks and pass active document IDs in attachment_ids.
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          {docs.map((doc) => (
            <div
              key={doc.id}
              className={`flex items-center justify-between gap-2 rounded-xl p-3 ${theme.cardSurface}`}
            >
              <div className="flex min-w-0 items-center gap-2.5">
                <div className="shrink-0 rounded-lg bg-emerald-500/15 p-2 text-emerald-400">
                  <FileText className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium">{doc.name}</p>
                  <p className={`text-[11px] ${theme.mutedText}`}>
                    {doc.pages} pgs · {doc.chunks} chunks · {doc.size} · {doc.status}
                    {doc.url && (
                      <>
                        {' · '}
                        <a
                          href={doc.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="underline hover:opacity-80"
                        >
                          Open PDF
                        </a>
                      </>
                    )}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => onToggleDoc(doc.id)}
                className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-semibold transition ${
                  doc.active ? 'bg-emerald-500 text-white' : theme.pillIdle
                }`}
              >
                {doc.active ? 'Active' : 'Muted'}
              </button>
            </div>
          ))}
        </div>
      )}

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
