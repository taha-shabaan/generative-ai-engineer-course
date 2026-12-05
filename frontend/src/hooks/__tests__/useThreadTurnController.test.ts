import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ChatRequestDto, ChatSseEvent } from '../../types/api';
import type { ModelProfile, ThreadRecord, VisitorIdentity } from '../../types/domain';
import {
  useThreadTurnController,
  type ChatApiAdapter,
  type ThreadsApiAdapter,
} from '../useThreadTurnController';

const mockModel: ModelProfile = {
  id: 'gemini-2.5-flash',
  name: 'Gemini 2.5 Flash',
  provider: 'gemini',
  tier: 'cloud',
  available: true,
  capabilities: { tools: true, vision: true, fast: true },
  contextWindow: '1M',
};

const mockIdentity: VisitorIdentity = {
  ownerType: 'public',
  ownerId: 'vis_test_1',
  quota: {
    turnsUsed: 0,
    turnsLimit: 15,
    threadsUsed: 0,
    threadsLimit: 5,
    windowHours: 24,
  },
};

function makeThread(overrides: Partial<ThreadRecord> = {}): ThreadRecord {
  const messages = overrides.messages ?? [
    {
      id: 'turn_u1',
      role: 'user',
      content: 'Hello',
      timestamp: '2026-11-29T10:00:00Z',
    },
  ];
  return {
    id: 'thr_1',
    title: 'Initial Thread',
    isTitleCustom: false,
    agentId: 'general',
    ownerType: 'public',
    ownerId: 'vis_test_1',
    isPinned: false,
    turnCount: overrides.turnCount ?? messages.length,
    lastMessagePreview: overrides.lastMessagePreview ?? '',
    messagesLoaded: overrides.messagesLoaded ?? true,
    createdAt: '2026-11-29T10:00:00Z',
    updatedAt: '2026-11-29T10:00:00Z',
    messages,
    ...overrides,
  };
}

function makeThreadsApi(overrides: Partial<ThreadsApiAdapter> = {}): ThreadsApiAdapter {
  return {
    fetchThreads: vi.fn().mockResolvedValue([]),
    fetchThreadById: vi.fn().mockImplementation(async (id) => makeThread({ id, messagesLoaded: true })),
    updateThread: vi.fn().mockImplementation(async (id, patch) =>
      makeThread({
        id,
        ...(patch.title !== undefined ? { title: patch.title, isTitleCustom: true } : {}),
        ...(patch.is_pinned !== undefined ? { isPinned: patch.is_pinned } : {}),
      }),
    ),
    deleteThread: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
}

describe('useThreadTurnController', () => {
  it('creates an optimistic temp_ thread, reconciles IDs on turn.started, and stamps refined title & model on turn.completed', async () => {
    const threadsApi = makeThreadsApi();
    let capturedPayload: ChatRequestDto | null = null;
    const chatApi: ChatApiAdapter = {
      async *streamChatTurn(payload) {
        capturedPayload = payload;
        yield {
          type: 'turn.started',
          thread_id: 'thr_server_42',
          turn_id: 'turn_asst_42',
          id_correlation: 'corr_42',
        } satisfies ChatSseEvent;
        yield {
          type: 'token.delta',
          delta: 'Hello ',
        } satisfies ChatSseEvent;
        yield {
          type: 'turn.completed',
          thread_id: 'thr_server_42',
          refined_title: 'Cairo Weather Summary',
          turn: {
            id: 'turn_asst_42',
            role: 'assistant',
            content: 'Hello from Gemini!',
            created_at: '2026-11-29T10:01:00Z',
            model_id: 'gemini-2.5-flash',
            model_name: 'Gemini 2.5 Flash',
            model_tier: 'cloud',
            latency_ms: 210,
            agent_id: 'general',
          },
        } satisfies ChatSseEvent;
      },
    };

    const setDraftPrompt = vi.fn();
    const clearPendingAttachments = vi.fn();
    const onTurnCompleted = vi.fn();

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi,
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: 'Check Cairo weather',
        setDraftPrompt,
        clearPendingAttachments,
        onTurnCompleted,
      }),
    );

    await waitFor(() => expect(threadsApi.fetchThreads).toHaveBeenCalledTimes(1));

    await act(async () => {
      await result.current.handleSendMessage();
    });

    expect(capturedPayload).toMatchObject({
      thread_id: undefined,
      agent_id: 'general',
      model_id: 'gemini-2.5-flash',
      message: 'Check Cairo weather',
    });
    expect(setDraftPrompt).toHaveBeenCalledWith('');
    expect(clearPendingAttachments).toHaveBeenCalledTimes(1);
    expect(result.current.activeThreadId).toBe('thr_server_42');
    expect(result.current.threads).toHaveLength(1);
    expect(result.current.threads[0].id).toBe('thr_server_42');
    expect(result.current.threads[0].title).toBe('Cairo Weather Summary');
    const assistantMsg = result.current.threads[0].messages.find((m) => m.role === 'assistant');
    expect(assistantMsg?.id).toBe('turn_asst_42');
    expect(assistantMsg?.content).toBe('Hello from Gemini!');
    expect(assistantMsg?.modelId).toBe('gemini-2.5-flash');
    expect(assistantMsg?.modelName).toBe('Gemini 2.5 Flash');
    expect(result.current.isStreaming).toBe(false);
    expect(onTurnCompleted).toHaveBeenCalledWith('Hello from Gemini!', true);
  });

  it('reconciles temp_ thread ID during turn.started before turn.completed arrives', async () => {
    const threadsApi = makeThreadsApi();
    let releaseCompletion: () => void = () => {};
    const completionGate = new Promise<void>((resolve) => {
      releaseCompletion = resolve;
    });

    const chatApi: ChatApiAdapter = {
      async *streamChatTurn() {
        yield {
          type: 'turn.started',
          thread_id: 'thr_live_99',
          turn_id: 'turn_live_99',
          id_correlation: 'corr_99',
        };
        await completionGate;
      },
    };

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi,
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: 'Start optimistic thread',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(threadsApi.fetchThreads).toHaveBeenCalledTimes(1));

    let sendPromise: Promise<void>;
    act(() => {
      sendPromise = result.current.handleSendMessage();
    });

    await waitFor(() => expect(result.current.activeThreadId).toBe('thr_live_99'));
    expect(result.current.threads[0].id).toBe('thr_live_99');
    expect(result.current.isStreaming).toBe(true);

    releaseCompletion();
    await act(async () => {
      await sendPromise!;
    });

    expect(result.current.isStreaming).toBe(false);
  });

  it('rolls back optimistic placeholder turn and surfaces error on turn.failed or rejected stream', async () => {
    const existing = makeThread({ id: 'thr_existing' });
    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([existing]),
    });

    const failingEventChatApi: ChatApiAdapter = {
      async *streamChatTurn() {
        yield {
          type: 'turn.started',
          thread_id: 'thr_existing',
          turn_id: 'turn_fail_1',
          id_correlation: 'corr_fail_1',
        };
        yield {
          type: 'turn.failed',
          code: 'MODEL_UNAVAILABLE',
          message: 'Upstream model timed out',
          error_class: 'transient',
        };
      },
    };

    const { result, rerender } = renderHook(
      ({ chatApi }: { chatApi: ChatApiAdapter }) =>
        useThreadTurnController({
          threadsApi,
          chatApi,
          identity: mockIdentity,
          activeModel: mockModel,
          compatibilityIssue: null,
          toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
          activeRagDocIds: [],
          pendingAttachments: [],
          geoLocation: null,
          draftPrompt: 'Trigger failure',
          setDraftPrompt: vi.fn(),
          clearPendingAttachments: vi.fn(),
        }),
      { initialProps: { chatApi: failingEventChatApi } },
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    act(() => {
      result.current.handleSelectThread('thr_existing');
    });

    await act(async () => {
      await result.current.handleSendMessage();
    });

    expect(result.current.threadActionError).toBe('Upstream model timed out');
    expect(result.current.threads[0].messages.some((m) => m.id === 'turn_fail_1')).toBe(false);
    expect(result.current.isStreaming).toBe(false);

    // Now test rejected promise on a brand-new thread
    const rejectingChatApi: ChatApiAdapter = {
      // eslint-disable-next-line require-yield
      async *streamChatTurn() {
        throw new Error('Network dropped');
      },
    };

    rerender({ chatApi: rejectingChatApi });

    act(() => {
      result.current.handleNewChat();
    });

    await act(async () => {
      await result.current.handleSendMessage();
    });

    expect(result.current.threadActionError).toBe('Network dropped');
    // Optimistic empty assistant placeholder is removed
    expect(
      result.current.threads.every((t) => !t.messages.some((m) => m.role === 'assistant' && m.content === '')),
    ).toBe(true);
    expect(result.current.isStreaming).toBe(false);
  });

  it('optimistically updates pin, rename, and delete and rolls back on API failure', async () => {
    const initialThread = makeThread({ id: 'thr_1', title: 'Original Title', isPinned: false });
    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([initialThread]),
      updateThread: vi.fn().mockRejectedValue(new Error('Update rejected')),
      deleteThread: vi.fn().mockRejectedValue(new Error('Delete rejected')),
    });

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi: {
          async *streamChatTurn() {
            // unused
          },
        },
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: '',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    act(() => {
      result.current.handleSelectThread('thr_1');
    });

    // Pin failure rolls back
    await act(async () => {
      await result.current.handleTogglePin('thr_1');
    });
    expect(result.current.threads[0].isPinned).toBe(false);
    expect(result.current.threadActionError).toBe('Update rejected');

    // Rename failure rolls back
    await act(async () => {
      await result.current.handleRenameThread('thr_1', 'Renamed Title');
    });
    expect(result.current.threads[0].title).toBe('Original Title');
    expect(result.current.threadActionError).toBe('Update rejected');

    // Delete failure rolls back thread AND activeThreadId
    await act(async () => {
      await result.current.handleDeleteThread('thr_1');
    });
    expect(result.current.threads).toHaveLength(1);
    expect(result.current.threads[0].id).toBe('thr_1');
    expect(result.current.activeThreadId).toBe('thr_1');
    expect(result.current.threadActionError).toBe('Delete rejected');
  });

  it('keeps isAgentLocked true via turnCount before lazy Turn hydration finishes', async () => {
    const unhydratedThread = makeThread({
      id: 'thr_unhydrated',
      agentId: 'weather',
      turnCount: 2,
      messagesLoaded: false,
      messages: [],
    });
    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([unhydratedThread]),
    });

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi: {
          async *streamChatTurn() {
            // unused
          },
        },
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: '',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    act(() => {
      result.current.handleSelectThread('thr_unhydrated');
    });

    expect(result.current.isAgentLocked).toBe(true);
    expect(result.current.activeAgentId).toBe('weather');

    // Switching agents on a locked unhydrated thread opens a new thread
    act(() => {
      result.current.handleSelectAgent('coding');
    });
    expect(result.current.activeThreadId).toBeNull();
    expect(result.current.activeAgentId).toBe('coding');
  });

  it('lazily hydrates unhydrated threads on selection, shows loading state, and ignores stale responses', async () => {
    const threadA = makeThread({
      id: 'thr_a',
      title: 'Thread A',
      agentId: 'weather',
      turnCount: 1,
      messagesLoaded: false,
      messages: [],
    });
    const threadB = makeThread({
      id: 'thr_b',
      title: 'Thread B',
      agentId: 'coding',
      turnCount: 1,
      messagesLoaded: false,
      messages: [],
    });

    let resolveA: (value: ThreadRecord) => void = () => {};
    let resolveB: (value: ThreadRecord) => void = () => {};
    const fetchThreadById = vi.fn((id: string) => {
      if (id === 'thr_a') {
        return new Promise<ThreadRecord>((resolve) => {
          resolveA = resolve;
        });
      }
      return new Promise<ThreadRecord>((resolve) => {
        resolveB = resolve;
      });
    });

    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([threadA, threadB]),
      fetchThreadById,
    });

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi: {
          async *streamChatTurn() {
            // unused
          },
        },
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: '',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(2));
    expect(result.current.isThreadLoading).toBe(false);

    // Select Thread A -> triggers fetchThreadById('thr_a') and sets loading
    act(() => {
      result.current.handleSelectThread('thr_a');
    });
    expect(fetchThreadById).toHaveBeenCalledWith('thr_a');
    expect(result.current.isThreadLoading).toBe(true);

    // Rapidly switch to Thread B before Thread A resolves
    act(() => {
      result.current.handleSelectThread('thr_b');
    });
    expect(fetchThreadById).toHaveBeenCalledWith('thr_b');
    expect(result.current.activeThreadId).toBe('thr_b');
    expect(result.current.isThreadLoading).toBe(true);

    // Thread B resolves first
    await act(async () => {
      resolveB(
        makeThread({
          id: 'thr_b',
          title: 'Thread B',
          agentId: 'coding',
          messagesLoaded: true,
          messages: [
            {
              id: 'turn_b1',
              role: 'user',
              content: 'Message B',
              timestamp: '2026-12-01T10:00:00Z',
            },
          ],
        }),
      );
    });

    expect(result.current.isThreadLoading).toBe(false);
    expect(result.current.activeThread?.id).toBe('thr_b');
    expect(result.current.activeThread?.messagesLoaded).toBe(true);
    expect(result.current.activeThread?.messages[0].content).toBe('Message B');

    // Stale Thread A resolves later -> must be ignored
    await act(async () => {
      resolveA(
        makeThread({
          id: 'thr_a',
          title: 'Thread A',
          agentId: 'weather',
          messagesLoaded: true,
          messages: [
            {
              id: 'turn_a1',
              role: 'user',
              content: 'Stale Message A',
              timestamp: '2026-12-01T10:00:00Z',
            },
          ],
        }),
      );
    });

    expect(result.current.activeThread?.id).toBe('thr_b');
    expect(result.current.threads.find((t) => t.id === 'thr_a')?.messagesLoaded).toBe(false);

    // Re-selecting already-hydrated Thread B does NOT call fetchThreadById again
    act(() => {
      result.current.handleSelectThread('thr_b');
    });
    expect(fetchThreadById).toHaveBeenCalledTimes(2);
    expect(result.current.isThreadLoading).toBe(false);
  });

  it('preserves already-hydrated messages and messagesLoaded across sidebar refreshes and ?q= searches', async () => {
    const summaryInitial = makeThread({
      id: 'thr_1',
      title: 'Initial Summary',
      turnCount: 2,
      lastMessagePreview: 'Old preview',
      messagesLoaded: false,
      messages: [],
    });
    const hydratedThread = makeThread({
      id: 'thr_1',
      title: 'Initial Summary',
      turnCount: 2,
      lastMessagePreview: 'Old preview',
      messagesLoaded: true,
      messages: [
        {
          id: 'turn_1',
          role: 'user',
          content: 'Hydrated question',
          timestamp: '2026-12-01T10:00:00Z',
        },
        {
          id: 'turn_2',
          role: 'assistant',
          content: 'Hydrated answer',
          timestamp: '2026-12-01T10:00:05Z',
        },
      ],
    });
    const summaryFromSearch = makeThread({
      id: 'thr_1',
      title: 'Updated via Summary',
      isPinned: true,
      turnCount: 3,
      lastMessagePreview: 'New search preview',
      messagesLoaded: false,
      messages: [],
    });
    const summaryFromRefresh = makeThread({
      id: 'thr_1',
      title: 'Refreshed Title',
      isPinned: true,
      turnCount: 3,
      lastMessagePreview: 'Refreshed preview',
      messagesLoaded: false,
      messages: [],
    });

    const fetchThreadsMock = vi
      .fn()
      .mockResolvedValueOnce([summaryInitial])
      .mockResolvedValueOnce([summaryFromSearch])
      .mockResolvedValueOnce([summaryFromRefresh]);

    const threadsApi = makeThreadsApi({
      fetchThreads: fetchThreadsMock,
      fetchThreadById: vi.fn().mockResolvedValue(hydratedThread),
    });

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi: {
          async *streamChatTurn() {
            // unused
          },
        },
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: '',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    // Hydrate thr_1 by selecting it
    await act(async () => {
      result.current.handleSelectThread('thr_1');
    });
    await waitFor(() => expect(result.current.activeThread?.messagesLoaded).toBe(true));
    expect(result.current.activeThread?.messages).toHaveLength(2);

    // Trigger ?q= search
    act(() => {
      result.current.setSearchQuery('outbox');
    });

    await waitFor(() => expect(fetchThreadsMock).toHaveBeenCalledWith('outbox'));
    await waitFor(() => expect(result.current.threads[0].title).toBe('Updated via Summary'));

    expect(result.current.threads[0].isPinned).toBe(true);
    expect(result.current.threads[0].turnCount).toBe(3);
    expect(result.current.threads[0].lastMessagePreview).toBe('New search preview');
    expect(result.current.threads[0].messagesLoaded).toBe(true);
    expect(result.current.threads[0].messages).toHaveLength(2);
    expect(result.current.threads[0].messages[1].content).toBe('Hydrated answer');

    // Trigger explicit sidebar refresh
    await act(async () => {
      await result.current.refreshThreads();
    });

    expect(result.current.threads[0].title).toBe('Refreshed Title');
    expect(result.current.threads[0].lastMessagePreview).toBe('Refreshed preview');
    expect(result.current.threads[0].messagesLoaded).toBe(true);
    expect(result.current.threads[0].messages).toHaveLength(2);
  });

  it('cancels in-flight hydration when deleting the active thread', async () => {
    const threadA = makeThread({
      id: 'thr_a',
      title: 'Thread A',
      turnCount: 1,
      messagesLoaded: false,
      messages: [],
    });

    let resolveA: (value: ThreadRecord) => void = () => {};
    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([threadA]),
      fetchThreadById: vi.fn(
        () =>
          new Promise<ThreadRecord>((resolve) => {
            resolveA = resolve;
          }),
      ),
    });

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi: {
          async *streamChatTurn() {
            // unused
          },
        },
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: '',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    act(() => {
      result.current.handleSelectThread('thr_a');
    });
    expect(result.current.isThreadLoading).toBe(true);
    expect(result.current.activeThreadId).toBe('thr_a');

    await act(async () => {
      await result.current.handleDeleteThread('thr_a');
    });

    expect(result.current.isThreadLoading).toBe(false);
    expect(result.current.activeThreadId).toBeNull();
    expect(result.current.threads).toHaveLength(0);

    // Late hydration resolution must not resurrect state or flip loading
    await act(async () => {
      resolveA(
        makeThread({
          id: 'thr_a',
          title: 'Thread A',
          messagesLoaded: true,
          messages: [
            {
              id: 'turn_a1',
              role: 'user',
              content: 'Stale content',
              timestamp: '2026-12-01T10:00:00Z',
            },
          ],
        }),
      );
    });

    expect(result.current.isThreadLoading).toBe(false);
    expect(result.current.activeThreadId).toBeNull();
    expect(result.current.threads).toHaveLength(0);
  });

  it('prevents late hydration from overwriting streaming messages when sending a message', async () => {
    const threadA = makeThread({
      id: 'thr_a',
      title: 'Thread A',
      turnCount: 1,
      messagesLoaded: false,
      messages: [],
    });

    let resolveA: (value: ThreadRecord) => void = () => {};
    let releaseStream: () => void = () => {};
    const streamGate = new Promise<void>((resolve) => {
      releaseStream = resolve;
    });

    const threadsApi = makeThreadsApi({
      fetchThreads: vi.fn().mockResolvedValue([threadA]),
      fetchThreadById: vi.fn(
        () =>
          new Promise<ThreadRecord>((resolve) => {
            resolveA = resolve;
          }),
      ),
    });

    const chatApi: ChatApiAdapter = {
      async *streamChatTurn() {
        yield {
          type: 'turn.started',
          thread_id: 'thr_a',
          turn_id: 'turn_live_1',
          id_correlation: 'corr_race_1',
        } satisfies ChatSseEvent;
        yield {
          type: 'token.delta',
          delta: 'Streaming reply',
        } satisfies ChatSseEvent;
        await streamGate;
        yield {
          type: 'turn.completed',
          thread_id: 'thr_a',
          turn: {
            id: 'turn_live_1',
            role: 'assistant',
            content: 'Streaming reply complete',
            created_at: '2026-12-01T10:01:00Z',
            model_id: 'gemini-2.5-flash',
            model_name: 'Gemini 2.5 Flash',
            model_tier: 'cloud',
            latency_ms: 120,
            agent_id: 'general',
          },
        } satisfies ChatSseEvent;
      },
    };

    const { result } = renderHook(() =>
      useThreadTurnController({
        threadsApi,
        chatApi,
        identity: mockIdentity,
        activeModel: mockModel,
        compatibilityIssue: null,
        toggles: { webSearch: false, rag: false, voiceAutoSpeak: false },
        activeRagDocIds: [],
        pendingAttachments: [],
        geoLocation: null,
        draftPrompt: 'New user message',
        setDraftPrompt: vi.fn(),
        clearPendingAttachments: vi.fn(),
      }),
    );

    await waitFor(() => expect(result.current.threads).toHaveLength(1));

    act(() => {
      result.current.handleSelectThread('thr_a');
    });
    expect(result.current.isThreadLoading).toBe(true);

    let sendPromise: Promise<void>;
    act(() => {
      sendPromise = result.current.handleSendMessage();
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(true));
    expect(result.current.isThreadLoading).toBe(false);
    expect(result.current.activeThread?.messages.some((m) => m.content === 'New user message')).toBe(true);

    // Late hydration resolves while streaming -> must be ignored
    await act(async () => {
      resolveA(
        makeThread({
          id: 'thr_a',
          title: 'Thread A',
          messagesLoaded: true,
          messages: [
            {
              id: 'turn_old_1',
              role: 'user',
              content: 'Old hydrated message',
              timestamp: '2026-12-01T09:00:00Z',
            },
          ],
        }),
      );
    });

    expect(result.current.activeThread?.messages.some((m) => m.content === 'New user message')).toBe(true);
    expect(result.current.activeThread?.messages.some((m) => m.id === 'turn_old_1')).toBe(false);

    releaseStream();
    await act(async () => {
      await sendPromise!;
    });

    expect(result.current.isStreaming).toBe(false);
    expect(
      result.current.activeThread?.messages.some((m) => m.content === 'Streaming reply complete'),
    ).toBe(true);
  });
});
