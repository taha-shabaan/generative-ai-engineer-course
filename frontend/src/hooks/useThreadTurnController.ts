import { useCallback, useEffect, useRef, useState } from 'react';
import { streamChatTurn } from '../api/chat';
import { ApiError } from '../api/client';
import { deleteThread, fetchThreadById, fetchThreads, updateThread } from '../api/threads';
import type { RuntimeGuardrailIssue } from '../components/models/GuardrailBanner';
import { getAgentMeta, type SpecializedAgentMeta } from '../config/agents';
import type { TurnDto, UploadResponseDto } from '../types/api';
import type {
  AgentId,
  Artifact,
  ChatMessage,
  ComposerToggles,
  ModelProfile,
  ThreadRecord,
  VisitorIdentity,
} from '../types/domain';

export interface ThreadsApiAdapter {
  fetchThreads: typeof fetchThreads;
  fetchThreadById: typeof fetchThreadById;
  updateThread: typeof updateThread;
  deleteThread: typeof deleteThread;
}

export interface ChatApiAdapter {
  streamChatTurn: typeof streamChatTurn;
}

export interface UseThreadTurnControllerOptions {
  threadsApi?: ThreadsApiAdapter;
  chatApi?: ChatApiAdapter;
  identity: VisitorIdentity | null;
  activeModel: ModelProfile | null;
  compatibilityIssue: unknown;
  toggles: ComposerToggles;
  activeRagDocIds: string[];
  pendingAttachments: UploadResponseDto[];
  geoLocation: { latitude: number; longitude: number } | null;
  draftPrompt: string;
  setDraftPrompt: (value: string) => void;
  clearPendingAttachments: () => void;
  onTurnCompleted?: (assistantContent: string, isNewThread: boolean) => void;
  onArtifactReady?: (artifact: Artifact) => void;
  onThreadSelected?: () => void;
  onNewChat?: () => void;
  onAgentSelected?: () => void;
}

export interface ThreadTurnControllerState {
  threads: ThreadRecord[];
  setThreads: React.Dispatch<React.SetStateAction<ThreadRecord[]>>;
  activeThreadId: string | null;
  setActiveThreadId: React.Dispatch<React.SetStateAction<string | null>>;
  activeThread: ThreadRecord | null;
  activeAgentId: AgentId;
  isAgentLocked: boolean;
  currentAgent: SpecializedAgentMeta;
  searchQuery: string;
  setSearchQuery: React.Dispatch<React.SetStateAction<string>>;
  threadActionError: string | null;
  setThreadActionError: React.Dispatch<React.SetStateAction<string | null>>;
  runtimeGuardrail: RuntimeGuardrailIssue | null;
  setRuntimeGuardrail: React.Dispatch<React.SetStateAction<RuntimeGuardrailIssue | null>>;
  isStreaming: boolean;
  isThreadLoading: boolean;
  activeThreadArtifacts: Artifact[];
  handleSelectThread: (threadId: string) => void;
  handleNewChat: () => void;
  handleSelectAgent: (agentId: AgentId) => void;
  handleTogglePin: (threadId: string) => Promise<void>;
  handleRenameThread: (threadId: string, newTitle: string) => Promise<void>;
  handleDeleteThread: (threadId: string) => Promise<void>;
  handleSendMessage: () => Promise<void>;
  refreshThreads: () => Promise<void>;
}

const DEFAULT_THREADS_API: ThreadsApiAdapter = {
  fetchThreads,
  fetchThreadById,
  updateThread,
  deleteThread,
};

const DEFAULT_CHAT_API: ChatApiAdapter = {
  streamChatTurn,
};

function mapTurnDtoToMessage(turn: TurnDto): ChatMessage {
  return {
    id: turn.id,
    role: turn.role,
    content: turn.content,
    timestamp: turn.created_at,
    modelId: turn.model_id,
    modelName: turn.model_name,
    modelTier: turn.model_tier,
    latencyMs: turn.latency_ms,
    agentId: turn.agent_id,
    artifacts: turn.artifacts,
  };
}

function mergeUpdatedThread(prev: ThreadRecord, updated: ThreadRecord): ThreadRecord {
  if (prev.messagesLoaded && !updated.messagesLoaded) {
    return {
      ...updated,
      messages: prev.messages,
      messagesLoaded: true,
    };
  }
  return updated;
}

function mergeThreadSummaries(existing: ThreadRecord[], incoming: ThreadRecord[]): ThreadRecord[] {
  if (existing.length === 0) {
    return incoming;
  }
  const existingById = new Map(existing.map((thread) => [thread.id, thread]));
  return incoming.map((item) => {
    const prev = existingById.get(item.id);
    return prev ? mergeUpdatedThread(prev, item) : item;
  });
}

function rollbackOptimisticTurn(
  threads: ThreadRecord[],
  threadId: string,
  assistantId: string,
  isNewThread: boolean,
): ThreadRecord[] {
  return threads
    .map((thread) =>
      thread.id === threadId
        ? {
            ...thread,
            messages: thread.messages.filter(
              (msg) => !(msg.id === assistantId && msg.content === ''),
            ),
          }
        : thread,
    )
    .filter((thread) => !(isNewThread && thread.id === threadId && thread.messages.length === 0));
}

/**
 * Manages Thread list, debounced search, Specialized Agent binding, optimistic Thread mutations,
 * and SSE Turn streaming with temp_ ID reconciliation and rollback.
 */
export function useThreadTurnController(
  options: UseThreadTurnControllerOptions,
): ThreadTurnControllerState {
  const {
    threadsApi = DEFAULT_THREADS_API,
    chatApi = DEFAULT_CHAT_API,
    identity,
    activeModel,
    compatibilityIssue,
    toggles,
    activeRagDocIds,
    pendingAttachments,
    geoLocation,
    draftPrompt,
    setDraftPrompt,
    clearPendingAttachments,
    onTurnCompleted,
    onArtifactReady,
    onThreadSelected,
    onNewChat,
    onAgentSelected,
  } = options;

  const [threads, setThreads] = useState<ThreadRecord[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [activeAgentId, setActiveAgentId] = useState<AgentId>('general');
  const [searchQuery, setSearchQuery] = useState('');
  const [threadActionError, setThreadActionError] = useState<string | null>(null);
  const [runtimeGuardrail, setRuntimeGuardrail] = useState<RuntimeGuardrailIssue | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isThreadLoading, setIsThreadLoading] = useState(false);
  const searchMountedRef = useRef(false);
  const hydrationRequestIdRef = useRef(0);

  const activeThread = threads.find((thread) => thread.id === activeThreadId) ?? null;
  const isAgentLocked = Boolean(
    activeThread && (activeThread.turnCount > 0 || activeThread.messages.length > 0),
  );
  const currentAgent = getAgentMeta(activeThread ? activeThread.agentId : activeAgentId);

  useEffect(() => {
    let cancelled = false;
    threadsApi
      .fetchThreads()
      .then((items) => {
        if (!cancelled) {
          setThreads((prev) => mergeThreadSummaries(prev, items));
        }
      })
      .catch(() => {
        // Non-blocking on initial shell mount if thread endpoint is unavailable
      });

    return () => {
      cancelled = true;
    };
  }, [threadsApi]);

  useEffect(() => {
    if (!searchMountedRef.current) {
      searchMountedRef.current = true;
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      threadsApi
        .fetchThreads(searchQuery)
        .then((items) => {
          if (!cancelled) {
            setThreads((prev) => mergeThreadSummaries(prev, items));
            setThreadActionError(null);
          }
        })
        .catch((err) => {
          if (!cancelled) {
            setThreadActionError(err instanceof Error ? err.message : 'Unable to search threads');
          }
        });
    }, 150);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [searchQuery, threadsApi]);

  const handleSelectThread = (threadId: string) => {
    const requestId = ++hydrationRequestIdRef.current;
    const selected = threads.find((thread) => thread.id === threadId);
    setActiveThreadId(threadId);
    if (selected) {
      setActiveAgentId(selected.agentId);
    }
    onThreadSelected?.();

    if (!selected || selected.messagesLoaded) {
      setIsThreadLoading(false);
      return;
    }

    setIsThreadLoading(true);
    void threadsApi
      .fetchThreadById(threadId)
      .then((hydrated) => {
        if (hydrationRequestIdRef.current !== requestId) {
          return;
        }
        setThreads((prev) =>
          prev.map((thread) =>
            thread.id === threadId ? { ...hydrated, messagesLoaded: true } : thread,
          ),
        );
        setIsThreadLoading(false);
      })
      .catch((err) => {
        if (hydrationRequestIdRef.current !== requestId) {
          return;
        }
        setThreadActionError(err instanceof Error ? err.message : 'Unable to load thread');
        setIsThreadLoading(false);
      });
  };

  const handleNewChat = () => {
    hydrationRequestIdRef.current += 1;
    setIsThreadLoading(false);
    setActiveThreadId(null);
    setActiveAgentId('general');
    onNewChat?.();
  };

  const handleSelectAgent = (agentId: AgentId) => {
    onAgentSelected?.();
    if (isAgentLocked && activeThread && agentId !== activeThread.agentId) {
      // Immutable agent binding: switching agents on a started thread opens a new thread
      hydrationRequestIdRef.current += 1;
      setIsThreadLoading(false);
      setActiveThreadId(null);
      setActiveAgentId(agentId);
      return;
    }
    setActiveAgentId(agentId);
  };

  const handleTogglePin = async (threadId: string) => {
    const target = threads.find((thread) => thread.id === threadId);
    if (!target) return;
    const nextPinned = !target.isPinned;
    const previous = threads;

    setThreadActionError(null);
    setThreads((prev) =>
      prev.map((thread) => (thread.id === threadId ? { ...thread, isPinned: nextPinned } : thread)),
    );

    try {
      const updated = await threadsApi.updateThread(threadId, { is_pinned: nextPinned });
      setThreads((prev) =>
        prev.map((thread) => (thread.id === threadId ? mergeUpdatedThread(thread, updated) : thread)),
      );
    } catch (err) {
      setThreads(previous);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to update pin status');
    }
  };

  const handleRenameThread = async (threadId: string, newTitle: string) => {
    const previous = threads;
    setThreadActionError(null);
    setThreads((prev) =>
      prev.map((thread) =>
        thread.id === threadId ? { ...thread, title: newTitle, isTitleCustom: true } : thread,
      ),
    );

    try {
      const updated = await threadsApi.updateThread(threadId, { title: newTitle });
      setThreads((prev) =>
        prev.map((thread) => (thread.id === threadId ? mergeUpdatedThread(thread, updated) : thread)),
      );
    } catch (err) {
      setThreads(previous);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to rename thread');
    }
  };

  const handleDeleteThread = async (threadId: string) => {
    const previous = threads;
    const previousActiveId = activeThreadId;
    setThreadActionError(null);
    setThreads((prev) => prev.filter((thread) => thread.id !== threadId));
    if (activeThreadId === threadId) {
      hydrationRequestIdRef.current += 1;
      setIsThreadLoading(false);
      setActiveThreadId(null);
    }

    try {
      await threadsApi.deleteThread(threadId);
    } catch (err) {
      setThreads(previous);
      setActiveThreadId(previousActiveId);
      setThreadActionError(err instanceof Error ? err.message : 'Failed to delete thread');
    }
  };

  const handleSendMessage = async () => {
    const trimmed = draftPrompt.trim();
    const attachmentIds = pendingAttachments.map((att) => att.id);
    const effectiveMessage = trimmed || (attachmentIds.length > 0 ? 'Analyze this meal photo' : '');
    if (!effectiveMessage || isStreaming || compatibilityIssue || !activeModel) {
      return;
    }

    hydrationRequestIdRef.current += 1;
    setIsThreadLoading(false);

    const isNewThread = !activeThread;
    let currentThreadId = activeThread ? activeThread.id : `temp_${Date.now()}`;
    let currentAssistantId = `temp_asst_${Date.now()}`;
    const nowIso = new Date().toISOString();

    const userMessage: ChatMessage = {
      id: `temp_user_${Date.now()}`,
      role: 'user',
      content: effectiveMessage,
      timestamp: nowIso,
    };
    const placeholderAssistant: ChatMessage = {
      id: currentAssistantId,
      role: 'assistant',
      content: '',
      timestamp: nowIso,
    };

    setDraftPrompt('');
    clearPendingAttachments();
    setThreadActionError(null);
    setRuntimeGuardrail(null);
    setIsStreaming(true);

    if (isNewThread) {
      const optimisticThread: ThreadRecord = {
        id: currentThreadId,
        title: effectiveMessage.slice(0, 48) || 'New chat',
        isTitleCustom: false,
        agentId: activeAgentId,
        ownerType: identity?.ownerType ?? 'public',
        ownerId: identity?.ownerId ?? 'public',
        isPinned: false,
        turnCount: 2,
        lastMessagePreview: effectiveMessage.slice(0, 140),
        messagesLoaded: true,
        createdAt: nowIso,
        updatedAt: nowIso,
        messages: [userMessage, placeholderAssistant],
      };
      setThreads((prev) => [optimisticThread, ...prev]);
      setActiveThreadId(currentThreadId);
    } else {
      setThreads((prev) =>
        prev.map((thread) =>
          thread.id === currentThreadId
            ? {
                ...thread,
                updatedAt: nowIso,
                messages: [...thread.messages, userMessage, placeholderAssistant],
              }
            : thread,
        ),
      );
    }

    try {
      const stream = chatApi.streamChatTurn({
        thread_id: isNewThread ? undefined : currentThreadId,
        agent_id: currentAgent.id,
        model_id: activeModel.id,
        message: effectiveMessage,
        toggles: {
          web_search: toggles.webSearch,
          rag: toggles.rag || activeRagDocIds.length > 0,
          voice_auto_speak: toggles.voiceAutoSpeak,
        },
        attachment_ids: [...activeRagDocIds, ...attachmentIds],
        location: currentAgent.id === 'weather' && geoLocation ? geoLocation : undefined,
      });

      for await (const event of stream) {
        if (event.type === 'turn.started') {
          const prevThreadId = currentThreadId;
          const prevAssistantId = currentAssistantId;
          currentThreadId = event.thread_id;
          currentAssistantId = event.turn_id;

          setActiveThreadId(currentThreadId);
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === prevThreadId
                ? {
                    ...thread,
                    id: currentThreadId,
                    messages: thread.messages.map((msg) =>
                      msg.id === prevAssistantId ? { ...msg, id: currentAssistantId } : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'token.delta') {
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === currentThreadId
                ? {
                    ...thread,
                    messages: thread.messages.map((msg) =>
                      msg.id === currentAssistantId
                        ? { ...msg, content: msg.content + event.delta }
                        : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'artifact.ready') {
          const artifact: Artifact = event.artifact;
          onArtifactReady?.(artifact);
          setThreads((prev) =>
            prev.map((thread) =>
              thread.id === currentThreadId
                ? {
                    ...thread,
                    messages: thread.messages.map((msg) =>
                      msg.id === currentAssistantId
                        ? { ...msg, artifacts: [...(msg.artifacts ?? []), artifact] }
                        : msg,
                    ),
                  }
                : thread,
            ),
          );
        } else if (event.type === 'turn.completed') {
          const completedMsg = mapTurnDtoToMessage(event.turn);
          const completedThreadId = event.thread_id;
          setThreads((prev) =>
            prev.map((thread) => {
              if (thread.id !== currentThreadId && thread.id !== completedThreadId) {
                return thread;
              }
              const updatedMessages = thread.messages.map((msg) =>
                msg.id === currentAssistantId ? completedMsg : msg,
              );
              return {
                ...thread,
                id: completedThreadId,
                title:
                  event.refined_title && !thread.isTitleCustom
                    ? event.refined_title
                    : thread.title,
                turnCount: updatedMessages.length,
                lastMessagePreview: completedMsg.content.slice(0, 140),
                messagesLoaded: true,
                updatedAt: completedMsg.timestamp,
                messages: updatedMessages,
              };
            }),
          );
          onTurnCompleted?.(completedMsg.content, isNewThread);
        } else if (event.type === 'turn.failed') {
          setThreadActionError(event.message);
          setThreads((prev) =>
            rollbackOptimisticTurn(prev, currentThreadId, currentAssistantId, isNewThread),
          );
        }
      }
    } catch (err) {
      if (err instanceof ApiError && (err.status === 402 || err.status === 429)) {
        setRuntimeGuardrail({
          status: err.status,
          code: err.code,
          message: err.message,
          correlationId: err.correlationId,
          retryAfterSeconds: err.retryAfterSeconds,
          breachedScope: err.breachedScope,
          budget: err.budget,
          suggestedFallbackModelId: err.suggestedFallbackModelId,
        });
      } else {
        const message =
          err instanceof ApiError
            ? err.message
            : err instanceof Error
              ? err.message
              : 'Unable to complete chat turn';
        setThreadActionError(message);
      }
      setThreads((prev) =>
        rollbackOptimisticTurn(prev, currentThreadId, currentAssistantId, isNewThread),
      );
    } finally {
      setIsStreaming(false);
    }
  };

  const activeThreadArtifacts: Artifact[] =
    activeThread?.messages.flatMap((msg) => msg.artifacts ?? []) ?? [];

  const refreshThreads = useCallback(async () => {
    const items = await threadsApi.fetchThreads();
    setThreads((prev) => mergeThreadSummaries(prev, items));
  }, [threadsApi]);

  return {
    threads,
    setThreads,
    activeThreadId,
    setActiveThreadId,
    activeThread,
    activeAgentId,
    isAgentLocked,
    currentAgent,
    searchQuery,
    setSearchQuery,
    threadActionError,
    setThreadActionError,
    runtimeGuardrail,
    setRuntimeGuardrail,
    isStreaming,
    isThreadLoading,
    activeThreadArtifacts,
    handleSelectThread,
    handleNewChat,
    handleSelectAgent,
    handleTogglePin,
    handleRenameThread,
    handleDeleteThread,
    handleSendMessage,
    refreshThreads,
  };
}
