import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, apiRequest } from '../client';
import { fetchModels } from '../models';
import { fetchThreadById, fetchThreads } from '../threads';

describe('API client and typed adapters', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('attaches credentials: include and X-Correlation-ID header', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const result = await apiRequest<{ ok: boolean }>('/api/health');
    expect(result.ok).toBe(true);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe('include');
    const headers = new Headers(init.headers);
    expect(headers.get('X-Correlation-ID')).toMatch(/^cor_/);
  });

  it('classifies 400 CAPABILITY_MISMATCH as permanent with fallback model id', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            code: 'CAPABILITY_MISMATCH',
            message: 'Model lacks tools capability',
            id_correlation: 'cor_server_123',
            suggested_fallback_model_id: 'gemini-2.5-flash',
          }),
          { status: 400, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );

    await expect(apiRequest('/api/chat', { method: 'POST', body: {} })).rejects.toMatchObject({
      name: 'ApiError',
      status: 400,
      code: 'CAPABILITY_MISMATCH',
      errorClass: 'permanent',
      correlationId: 'cor_server_123',
      suggestedFallbackModelId: 'gemini-2.5-flash',
    } satisfies Partial<ApiError>);
  });

  it('classifies 503 LOCAL_RUNTIME_OFFLINE and network failures as transient', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            code: 'LOCAL_RUNTIME_OFFLINE',
            message: 'Ollama is offline',
          }),
          { status: 503, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    );

    await expect(apiRequest('/api/chat', { method: 'POST', body: {} })).rejects.toMatchObject({
      status: 503,
      code: 'LOCAL_RUNTIME_OFFLINE',
      errorClass: 'transient',
    });

    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(apiRequest('/api/models')).rejects.toMatchObject({
      code: 'NETWORK_ERROR',
      errorClass: 'transient',
    });

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response('<!doctype html><html></html>', {
          status: 200,
          headers: { 'Content-Type': 'text/html' },
        }),
      ),
    );
    await expect(apiRequest('/api/auth/me')).rejects.toMatchObject({
      status: 503,
      code: 'BACKEND_UNREACHABLE',
      errorClass: 'transient',
    });
  });

  it('maps /api/models and /api/threads DTOs cleanly to domain types', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              cloud: [
                {
                  id: 'gemini-2.5-flash',
                  name: 'Gemini 2.5 Flash',
                  provider: 'gemini',
                  tier: 'cloud',
                  available: true,
                  capabilities: { tools: true, vision: true, fast: true },
                  context_window: '1M',
                },
              ],
              local: [],
              local_runtime: { status: 'offline', engine: 'ollama' },
            }),
            { status: 200 },
          ),
        )
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              threads: [
                {
                  id: 'thr_1',
                  title: 'Cairo Weather',
                  agent_id: 'weather',
                  owner_type: 'public',
                  owner_id: 'vis_1',
                  is_pinned: false,
                  created_at: '2026-11-29T10:00:00Z',
                  updated_at: '2026-11-29T10:05:00Z',
                  turns: [
                    {
                      id: 'turn_1',
                      role: 'assistant',
                      content: '24°C and sunny',
                      created_at: '2026-11-29T10:05:00Z',
                      model_id: 'gemini-2.5-flash',
                      model_name: 'Gemini 2.5 Flash',
                      model_tier: 'cloud',
                      latency_ms: 320,
                    },
                  ],
                },
              ],
            }),
            { status: 200 },
          ),
        ),
    );

    const catalog = await fetchModels();
    expect(catalog.cloud[0].contextWindow).toBe('1M');
    expect(catalog.localRuntime.status).toBe('offline');

    const threads = await fetchThreads();
    expect(threads[0].agentId).toBe('weather');
    expect(threads[0].messages[0].modelName).toBe('Gemini 2.5 Flash');
    expect(threads[0].messages[0].latencyMs).toBe(320);
    expect(threads[0].messagesLoaded).toBe(true);
    expect(threads[0].turnCount).toBe(1);
    expect(threads[0].lastMessagePreview).toBe('');
  });

  it('maps lightweight Thread Summary DTOs without turns and hydrated fetchThreadById DTOs', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              threads: [
                {
                  id: 'thr_summary_1',
                  title: 'Outbox Architecture',
                  agent_id: 'coding',
                  owner_type: 'public',
                  owner_id: 'vis_1',
                  is_pinned: true,
                  turn_count: 4,
                  last_message_preview: 'Persist events atomically.',
                  created_at: '2026-12-01T10:00:00Z',
                  updated_at: '2026-12-01T10:05:00Z',
                },
              ],
            }),
            { status: 200 },
          ),
        )
        .mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              id: 'thr_summary_1',
              title: 'Outbox Architecture',
              agent_id: 'coding',
              owner_type: 'public',
              owner_id: 'vis_1',
              is_pinned: true,
              turn_count: 4,
              last_message_preview: 'Persist events atomically.',
              created_at: '2026-12-01T10:00:00Z',
              updated_at: '2026-12-01T10:05:00Z',
              turns: [
                {
                  id: 'turn_1',
                  role: 'user',
                  content: 'Explain outbox',
                  created_at: '2026-12-01T10:00:00Z',
                },
              ],
            }),
            { status: 200 },
          ),
        ),
    );

    const summaries = await fetchThreads();
    expect(summaries[0].turnCount).toBe(4);
    expect(summaries[0].lastMessagePreview).toBe('Persist events atomically.');
    expect(summaries[0].messagesLoaded).toBe(false);
    expect(summaries[0].messages).toEqual([]);

    const hydrated = await fetchThreadById('thr_summary_1');
    expect(hydrated.turnCount).toBe(4);
    expect(hydrated.lastMessagePreview).toBe('Persist events atomically.');
    expect(hydrated.messagesLoaded).toBe(true);
    expect(hydrated.messages).toHaveLength(1);
  });
});
