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
  return {
    id: 'thr_1',
    title: 'Initial Thread',
    isTitleCustom: false,
    agentId: 'general',
    ownerType: 'public',
    ownerId: 'vis_test_1',
    isPinned: false,
    createdAt: '2026-11-29T10:00:00Z',
    updatedAt: '2026-11-29T10:00:00Z',
    messages: [
      {
        id: 'turn_u1',
        role: 'user',
        content: 'Hello',
        timestamp: '2026-11-29T10:00:00Z',
      },
    ],
    ...overrides,
  };
}

function makeThreadsApi(overrides: Partial<ThreadsApiAdapter> = {}): ThreadsApiAdapter {
  return {
    fetchThreads: vi.fn().mockResolvedValue([]),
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
});
