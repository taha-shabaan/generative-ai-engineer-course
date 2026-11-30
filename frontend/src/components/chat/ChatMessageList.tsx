import { Cloud, Code2, Cpu, FileText, PanelRight, Table2 } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { Artifact, ChatMessage, RightPanelTab } from '../../types/domain';

interface ChatMessageListProps {
  theme: HubThemeTokens;
  messages: ChatMessage[];
  isStreaming: boolean;
  onOpenPanel: (tab: RightPanelTab) => void;
}

function getTabForArtifact(artifact: Artifact): RightPanelTab {
  if (artifact.kind === 'sheet') return 'sheets';
  if (artifact.kind === 'rag_doc') return 'rag';
  return 'code';
}

export function ChatMessageList({
  theme,
  messages,
  isStreaming,
  onOpenPanel,
}: ChatMessageListProps) {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      {messages.map((message, index) => {
        const isAssistant = message.role === 'assistant';
        const isLast = index === messages.length - 1;
        const firstArtifact = message.artifacts?.[0];

        return (
          <div
            key={message.id}
            className={`flex ${isAssistant ? 'justify-start' : 'justify-end'}`}
          >
            <div
              className={`max-w-[85%] text-sm leading-relaxed ${
                isAssistant ? theme.botBubble : theme.userBubble
              }`}
            >
              <div className="whitespace-pre-wrap">
                {message.content || (isAssistant && isStreaming && isLast ? 'Thinking...' : '')}
              </div>

              {isAssistant && firstArtifact && (
                <div className="mt-2.5">
                  <button
                    type="button"
                    onClick={() => onOpenPanel(getTabForArtifact(firstArtifact))}
                    className={`inline-flex items-center gap-2 rounded-xl px-3 py-1.5 text-xs font-medium transition ${theme.pillIdle}`}
                  >
                    {firstArtifact.kind === 'sheet' ? (
                      <Table2 className="h-3.5 w-3.5 text-emerald-500" />
                    ) : firstArtifact.kind === 'rag_doc' ? (
                      <FileText className="h-3.5 w-3.5 text-amber-500" />
                    ) : (
                      <Code2 className="h-3.5 w-3.5 text-cyan-500" />
                    )}
                    <span>Inspect in Workspace Panel ({message.artifacts?.length})</span>
                    <PanelRight className="h-3.5 w-3.5 opacity-70" />
                  </button>
                </div>
              )}

              {isAssistant && (message.modelName || message.modelId) && (
                <div
                  data-testid="turn-model-stamp"
                  className={`mt-2 flex flex-wrap items-center gap-1.5 text-[11px] ${theme.mutedText}`}
                >
                  <span className="inline-flex items-center gap-1 font-medium">
                    {message.modelTier === 'local' ? (
                      <Cpu className="h-3 w-3" />
                    ) : (
                      <Cloud className="h-3 w-3" />
                    )}
                    {message.modelName || message.modelId}
                  </span>
                  {message.modelTier && (
                    <span className={`rounded-full px-1.5 py-0.5 text-[10px] capitalize ${theme.pillIdle}`}>
                      {message.modelTier}
                    </span>
                  )}
                  {message.latencyMs !== undefined && (
                    <span className="font-mono text-[10px]">{message.latencyMs}ms</span>
                  )}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
