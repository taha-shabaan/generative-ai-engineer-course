import { useState } from 'react';
import { Check, Copy, Eye } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact } from '../../types/domain';

interface CodeArtifactsTabProps {
  theme: HubThemeTokens;
  artifacts: Artifact[];
}

function isPreviewArtifact(artifact: Artifact): boolean {
  return artifact.kind === 'preview' || Boolean(artifact.path?.startsWith('preview://'));
}

export function CodeArtifactsTab({ theme, artifacts }: CodeArtifactsTabProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  if (artifacts.length === 0) {
    return (
      <div className={`rounded-xl p-4 text-xs ${theme.cardSurface}`}>
        <p className="font-medium">09 · Code &amp; Live Preview</p>
        <p className={`mt-1.5 ${theme.mutedText}`}>
          Multi-file code outputs and live previews appear here when generated.
        </p>
      </div>
    );
  }

  const activeArtifact = artifacts.find((item) => item.id === selectedId) ?? artifacts[0];
  const isPreview = isPreviewArtifact(activeArtifact);

  const handleCopy = () => {
    void navigator.clipboard?.writeText(activeArtifact.content).catch(() => {
      // Clipboard API may be unavailable in non-HTTPS contexts
    });
    setCopiedId(activeArtifact.id);
    window.setTimeout(() => {
      setCopiedId((prev) => (prev === activeArtifact.id ? null : prev));
    }, 1500);
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1 overflow-x-auto">
          {artifacts.map((artifact) => {
            const active = artifact.id === activeArtifact.id;
            return (
              <button
                key={artifact.id}
                type="button"
                onClick={() => setSelectedId(artifact.id)}
                className={`flex shrink-0 items-center gap-1 rounded-lg px-2.5 py-1 font-mono text-xs transition ${
                  active ? theme.pillActive : theme.pillIdle
                }`}
              >
                {isPreviewArtifact(artifact) && <Eye className="h-3 w-3" />}
                <span>{artifact.title || artifact.path || artifact.id}</span>
              </button>
            );
          })}
        </div>
        {!isPreview && (
          <button
            type="button"
            onClick={handleCopy}
            className={`flex shrink-0 items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium ${theme.pillIdle}`}
          >
            {copiedId === activeArtifact.id ? (
              <Check className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )}
            <span>{copiedId === activeArtifact.id ? 'Copied' : 'Copy'}</span>
          </button>
        )}
      </div>

      {isPreview ? (
        <div className={`overflow-hidden rounded-xl border ${theme.divider}`}>
          <div className="flex items-center justify-between border-b border-white/10 bg-black/20 px-3 py-2 font-mono text-[11px]">
            <span className="truncate">{activeArtifact.path || activeArtifact.title}</span>
            <div className="flex items-center gap-2">
              {activeArtifact.url && (
                <a
                  href={activeArtifact.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sky-400 underline hover:opacity-80"
                >
                  Open media
                </a>
              )}
              <span className="text-emerald-400">sandboxed</span>
            </div>
          </div>
          {!activeArtifact.content && activeArtifact.url ? (
            <div className="bg-slate-950 p-4">
              <img
                src={activeArtifact.url}
                alt={activeArtifact.title}
                className="mx-auto max-h-64 rounded-lg object-contain"
              />
            </div>
          ) : (
            <iframe
              title={activeArtifact.title}
              sandbox="allow-scripts"
              srcDoc={activeArtifact.content}
              className="h-64 w-full bg-white"
            />
          )}
        </div>
      ) : (
        <div className={`overflow-hidden rounded-xl border ${theme.divider} bg-[#141414] text-neutral-100`}>
          <div className="flex items-center justify-between border-b border-white/10 bg-black/30 px-3 py-2 font-mono text-[11px] text-neutral-400">
            <span className="truncate">{activeArtifact.path || activeArtifact.title}</span>
            {activeArtifact.language && (
              <span className="ml-2 shrink-0 text-emerald-400">{activeArtifact.language}</span>
            )}
          </div>
          <pre className="overflow-x-auto p-3 font-mono text-[11px] leading-relaxed">
            <code>{activeArtifact.content}</code>
          </pre>
        </div>
      )}
    </div>
  );
}
