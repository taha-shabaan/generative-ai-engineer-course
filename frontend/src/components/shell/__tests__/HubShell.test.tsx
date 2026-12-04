import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HubShell } from '../HubShell';

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const DEFAULT_MODELS_PAYLOAD = {
  cloud: [
    {
      id: 'gemini-2.5-flash',
      name: 'Gemini 2.5 Flash',
      provider: 'Google',
      tier: 'cloud',
      runtime: 'cloud',
      available: true,
      capabilities: { tools: true, vision: true, fast: true, reasoning: false },
      context_window: '1M',
      badge: 'Default',
    },
    {
      id: 'grok-2',
      name: 'Grok 2',
      provider: 'xAI',
      tier: 'cloud',
      runtime: 'cloud',
      available: false,
      capabilities: { tools: true, vision: true, fast: false, reasoning: false },
      context_window: '128K',
    },
  ],
  local: [
    {
      id: 'ollama/qwen2.5:14b',
      name: 'qwen2.5:14b',
      provider: 'Ollama',
      tier: 'local',
      runtime: 'ollama',
      available: true,
      capabilities: { tools: true, vision: false, fast: false, reasoning: false },
      context_window: '32K',
    },
  ],
  local_runtime: {
    status: 'online',
    engine: 'ollama',
    cached_at: '2026-11-29T14:30:00Z',
  },
};

function createFetchStub(
  authPayload: unknown,
  modelsPayload: unknown = DEFAULT_MODELS_PAYLOAD,
) {
  return vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.includes('/api/models')) {
      return Promise.resolve(jsonResponse(modelsPayload));
    }
    return Promise.resolve(jsonResponse(authPayload));
  });
}

describe('HubShell', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('bootstraps GET /api/auth/me with credentials and renders Guest Sandbox quota without Always-On Capabilities', async () => {
    const fetchMock = createFetchStub({
      owner_type: 'public',
      owner_id: 'vis_abc123',
      quota: {
        turns_used: 2,
        turns_limit: 15,
        threads_used: 1,
        threads_limit: 5,
        window_hours: 24,
      },
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toHaveTextContent('2 / 15 turns · 24h');
    });
    expect(screen.getByTestId('quota-threads')).toHaveTextContent('1 / 5 threads');
    expect(screen.queryByText(/Always-On Capabilities/i)).not.toBeInTheDocument();

    const authCall = fetchMock.mock.calls.find(([url]) => String(url).includes('/api/auth/me'));
    expect(authCall).toBeDefined();
    const [, init] = authCall as [string, RequestInit];
    expect(init.credentials).toBe('include');
  });

  it('toggles between Slate dark and Editorial light themes with localStorage persistence', async () => {
    vi.stubGlobal(
      'fetch',
      createFetchStub({
        owner_type: 'public',
        owner_id: 'vis_theme_test',
        quota: {
          turns_used: 0,
          turns_limit: 15,
          threads_used: 0,
          threads_limit: 5,
          window_hours: 24,
        },
      }),
    );

    const { unmount } = render(<HubShell />);
    expect(screen.getByTestId('hub-shell')).toHaveAttribute('data-theme-mode', 'dark');

    fireEvent.click(screen.getByRole('button', { name: /Switch to Editorial light theme/i }));
    expect(screen.getByTestId('hub-shell')).toHaveAttribute('data-theme-mode', 'light');
    expect(window.localStorage.getItem('hub_theme_mode')).toBe('light');

    unmount();
    render(<HubShell />);
    expect(screen.getByTestId('hub-shell')).toHaveAttribute('data-theme-mode', 'light');
  });

  it('toggles the collapsible right workspace panel and switches tabs', async () => {
    vi.stubGlobal(
      'fetch',
      createFetchStub({
        owner_type: 'public',
        owner_id: 'vis_panel_test',
        quota: null,
      }),
    );

    render(<HubShell />);
    expect(screen.queryByLabelText('Workspace panel')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));
    expect(screen.getByLabelText('Workspace panel')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /07 RAG Docs/i }));
    expect(screen.getByText(/07 · RAG Document Index/i)).toBeInTheDocument();
  });

  it('renders grouped Cloud and Local models in the Model Picker, shows unavailable badge, and switches active model', async () => {
    vi.stubGlobal(
      'fetch',
      createFetchStub({
        owner_type: 'public',
        owner_id: 'vis_models_test',
        quota: null,
      }),
    );

    render(<HubShell />);

    const trigger = await screen.findByRole('button', {
      name: /Select Cloud or Local LLM Model Profile/i,
    });
    await waitFor(() => {
      expect(trigger).toHaveTextContent('Gemini 2.5 Flash');
    });

    fireEvent.click(trigger);

    expect(screen.getByText(/Cloud Runtimes/i)).toBeInTheDocument();
    expect(screen.getByText(/Local Runtimes/i)).toBeInTheDocument();

    // Unavailable Cloud model remains visible with status badge and disabled button
    expect(screen.getByText('Server key unset')).toBeInTheDocument();
    const grokButton = screen.getByRole('button', { name: /Grok 2/i });
    expect(grokButton).toBeDisabled();

    // Switch to Local model
    fireEvent.click(screen.getByRole('button', { name: /qwen2\.5:14b/i }));
    expect(trigger).toHaveTextContent('qwen2.5:14b');
  });

  it('shows offline Local runtime banner and refreshes local models via POST /api/models/refresh when Probe is clicked', async () => {
    const offlinePayload = {
      cloud: DEFAULT_MODELS_PAYLOAD.cloud,
      local: [],
      local_runtime: { status: 'offline', engine: null, cached_at: null },
    };
    const refreshedPayload = {
      cloud: DEFAULT_MODELS_PAYLOAD.cloud,
      local: [
        {
          id: 'ollama/deepseek-r1:8b',
          name: 'deepseek-r1:8b',
          provider: 'Ollama',
          tier: 'local',
          runtime: 'ollama',
          available: true,
          capabilities: { tools: false, vision: false, fast: false, reasoning: true },
          context_window: '64K',
        },
      ],
      local_runtime: {
        status: 'online',
        engine: 'ollama',
        cached_at: '2026-11-29T14:35:00Z',
      },
    };

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/models/refresh') && init?.method === 'POST') {
        return Promise.resolve(jsonResponse(refreshedPayload));
      }
      if (url.includes('/api/models')) {
        return Promise.resolve(jsonResponse(offlinePayload));
      }
      return Promise.resolve(
        jsonResponse({ owner_type: 'public', owner_id: 'vis_probe_test', quota: null }),
      );
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    const trigger = await screen.findByRole('button', {
      name: /Select Cloud or Local LLM Model Profile/i,
    });
    await waitFor(() => {
      expect(trigger).toHaveTextContent('Gemini 2.5 Flash');
    });

    fireEvent.click(trigger);

    expect(screen.getByText(/Local runtime unreachable/i)).toBeInTheDocument();
    expect(screen.getByText('Offline')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Probe' }));

    await waitFor(() => {
      expect(screen.getByText('deepseek-r1:8b')).toBeInTheDocument();
    });
    expect(screen.queryByText(/Local runtime unreachable/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Online \(30s cache\)/i)).toBeInTheDocument();
  });

  it('loads threads on mount, buckets them into Pinned, Today, and Previous 7 Days, and renders selected thread messages', async () => {
    const now = new Date();
    const threeDaysAgo = new Date(now.getTime() - 3 * 24 * 60 * 60 * 1000).toISOString();
    const todayIso = now.toISOString();

    const threadsPayload = {
      threads: [
        {
          id: 'thr_pinned',
          title: 'Pinned Architecture',
          agent_id: 'coding',
          owner_type: 'public',
          owner_id: 'vis_1',
          is_pinned: true,
          created_at: threeDaysAgo,
          updated_at: threeDaysAgo,
          turns: [],
        },
        {
          id: 'thr_today',
          title: 'Cairo Weather Check',
          agent_id: 'weather',
          owner_type: 'public',
          owner_id: 'vis_1',
          is_pinned: false,
          created_at: todayIso,
          updated_at: todayIso,
          turns: [
            {
              id: 'turn_1',
              role: 'user',
              content: 'What is the weather in Cairo?',
              created_at: todayIso,
            },
            {
              id: 'turn_2',
              role: 'assistant',
              content: 'Sunny 27C in Cairo today.',
              created_at: todayIso,
            },
          ],
        },
        {
          id: 'thr_prev',
          title: 'Last Week Budget',
          agent_id: 'sheets',
          owner_type: 'public',
          owner_id: 'vis_1',
          is_pinned: false,
          created_at: threeDaysAgo,
          updated_at: threeDaysAgo,
          turns: [],
        },
      ],
    };

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/auth/me')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({ owner_type: 'public', owner_id: 'vis_1', quota: null }),
              { status: 200 },
            ),
          );
        }
        if (url.includes('/api/threads')) {
          return Promise.resolve(new Response(JSON.stringify(threadsPayload), { status: 200 }));
        }
        if (url.includes('/api/models')) {
          return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
        }
        return Promise.resolve(new Response('{}', { status: 404 }));
      }),
    );

    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByText('Pinned Architecture')).toBeInTheDocument();
    });
    expect(screen.getByText('Pinned')).toBeInTheDocument();
    expect(screen.getByText('Today')).toBeInTheDocument();
    expect(screen.getByText('Previous 7 Days')).toBeInTheDocument();
    expect(screen.getByText('Cairo Weather Check')).toBeInTheDocument();
    expect(screen.getByText('Last Week Budget')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Cairo Weather Check/i }));
    expect(screen.getByText('What is the weather in Cairo?')).toBeInTheDocument();
    expect(screen.getByText('Sunny 27C in Cairo today.')).toBeInTheDocument();
  });

  it('supports search, pin, rename, delete, and rolls back optimistic delete on API failure', async () => {
    const nowIso = new Date().toISOString();
    const initialThread = {
      id: 'thr_1',
      title: 'Initial Title',
      agent_id: 'general',
      owner_type: 'public',
      owner_id: 'vis_1',
      is_pinned: false,
      created_at: nowIso,
      updated_at: nowIso,
      turns: [],
    };

    let shouldFailDelete = true;
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? 'GET';

      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          new Response(JSON.stringify({ owner_type: 'public', owner_id: 'vis_1', quota: null }), {
            status: 200,
          }),
        );
      }
      if (url.includes('/api/models')) {
        return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      }
      if (url.includes('/api/threads?q=cairo')) {
        return Promise.resolve(
          new Response(JSON.stringify({ threads: [{ ...initialThread, title: 'Cairo Renamed' }] }), {
            status: 200,
          }),
        );
      }
      if (url.endsWith('/api/threads') && method === 'GET') {
        return Promise.resolve(new Response(JSON.stringify({ threads: [initialThread] }), { status: 200 }));
      }
      if (url.endsWith('/api/threads/thr_1') && method === 'PATCH') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ...initialThread,
              ...body,
              is_title_custom: body.title ? true : initialThread.is_pinned,
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith('/api/threads/thr_1') && method === 'DELETE') {
        if (shouldFailDelete) {
          return Promise.resolve(
            new Response(JSON.stringify({ code: 'SERVER_ERROR', message: 'Delete failed' }), {
              status: 500,
            }),
          );
        }
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);
    await waitFor(() => expect(screen.getByText('Initial Title')).toBeInTheDocument());

    // Pin thread
    fireEvent.click(screen.getByRole('button', { name: /Pin thread/i }));
    await waitFor(() => expect(screen.getByText('Pinned')).toBeInTheDocument());

    // Rename inline
    fireEvent.click(screen.getByRole('button', { name: /Rename thread/i }));
    const renameInput = screen.getByLabelText('Edit thread title');
    fireEvent.change(renameInput, { target: { value: 'Cairo Renamed' } });
    fireEvent.keyDown(renameInput, { key: 'Enter' });
    await waitFor(() => expect(screen.getByText('Cairo Renamed')).toBeInTheDocument());

    // Failed delete rolls back and shows alert
    fireEvent.click(screen.getByRole('button', { name: /Delete thread/i }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Delete failed'));
    expect(screen.getByText('Cairo Renamed')).toBeInTheDocument();

    // Successful delete removes thread
    shouldFailDelete = false;
    fireEvent.click(screen.getByRole('button', { name: /Delete thread/i }));
    await waitFor(() => expect(screen.queryByText('Cairo Renamed')).not.toBeInTheDocument());

    // Search triggers GET /api/threads?q=cairo
    fireEvent.change(screen.getByLabelText('Search threads'), { target: { value: 'cairo' } });
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/threads?q=cairo'),
        expect.any(Object),
      );
    });
  });

  it('locks Specialized Agent after Turn 1 and starts a new thread when switching agents', async () => {
    const nowIso = new Date().toISOString();
    const weatherThread = {
      id: 'thr_weather',
      title: 'Weather Thread',
      agent_id: 'weather',
      owner_type: 'public',
      owner_id: 'vis_1',
      is_pinned: false,
      created_at: nowIso,
      updated_at: nowIso,
      turns: [
        {
          id: 't1',
          role: 'user',
          content: 'Forecast for Cairo?',
          created_at: nowIso,
        },
      ],
    };

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/auth/me')) {
          return Promise.resolve(
            new Response(JSON.stringify({ owner_type: 'public', owner_id: 'vis_1', quota: null }), {
              status: 200,
            }),
          );
        }
        if (url.includes('/api/threads')) {
          return Promise.resolve(
            new Response(JSON.stringify({ threads: [weatherThread] }), { status: 200 }),
          );
        }
        if (url.includes('/api/models')) {
          return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
        }
        return Promise.resolve(new Response('{}', { status: 404 }));
      }),
    );

    render(<HubShell />);
    await waitFor(() => expect(screen.getByText('Weather Thread')).toBeInTheDocument());

    // Select thread with Turn 1 -> agent becomes locked to Weather AI
    fireEvent.click(screen.getByRole('button', { name: /Weather Thread/i }));
    expect(screen.getByTestId('active-agent-label')).toHaveTextContent('Weather AI');
    expect(screen.getByTestId('agent-lock-indicator')).toBeInTheDocument();
    expect(screen.getByText('Forecast for Cairo?')).toBeInTheDocument();

    // Switching to Coding & Artifacts starts a new thread (clears old messages & unlocks)
    fireEvent.click(screen.getByRole('button', { name: /Choose Specialized Agent/i }));
    expect(screen.getByText(/Switching agent starts a new thread/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('menuitem', { name: /06 · Coding & Artifacts/i }));

    expect(screen.getByTestId('active-agent-label')).toHaveTextContent('Coding & Artifacts');
    expect(screen.queryByTestId('agent-lock-indicator')).not.toBeInTheDocument();
    expect(screen.queryByText('Forecast for Cairo?')).not.toBeInTheDocument();
  });

  it('shows Guardrail Banner with 1-click fallback and disables Send on capability mismatch', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/models')) {
          return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
        }
        if (url.includes('/api/threads')) {
          return Promise.resolve(jsonResponse({ threads: [] }));
        }
        return Promise.resolve(
          jsonResponse({ owner_type: 'public', owner_id: 'vis_guardrail', quota: null }),
        );
      }),
    );

    render(<HubShell />);
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: /Select Cloud or Local LLM Model Profile/i }),
      ).toBeInTheDocument(),
    );

    // Switch to local model qwen2.5:14b (tools: true, vision: false)
    fireEvent.click(
      screen.getByRole('button', { name: /Select Cloud or Local LLM Model Profile/i }),
    );
    fireEvent.click(screen.getByRole('button', { name: /qwen2\.5:14b/i }));

    // Select Food Photo Vision (requires vision: true)
    fireEvent.click(screen.getByRole('button', { name: /Choose Specialized Agent/i }));
    fireEvent.click(screen.getByRole('menuitem', { name: /04 · Food Photo Vision/i }));

    // Type a prompt
    const input = screen.getByLabelText('Message input');
    fireEvent.change(input, { target: { value: 'Analyze my lunch plate' } });

    // Guardrail banner renders and Send button is disabled
    const banner = screen.getByTestId('guardrail-banner');
    expect(banner).toHaveTextContent(/vision/i);
    expect(screen.getByRole('button', { name: 'Send message' })).toBeDisabled();

    // 1-click fallback switches to Gemini 2.5 Flash and enables Send
    fireEvent.click(screen.getByRole('button', { name: /Switch to Gemini 2\.5 Flash/i }));
    expect(screen.queryByTestId('guardrail-banner')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send message' })).not.toBeDisabled();
  });

  it('streams SSE chat turns, updates Turn-1 title, stamps model/latency, and renders Artifacts in Workspace Panel', async () => {
    const encoder = new TextEncoder();
    const sseChunks = [
      'data: {"type":"turn.started","thread_id":"thr_sse_1","turn_id":"turn_a1","id_correlation":"cor_1"}\n\n',
      'data: {"type":"token.delta","delta":"Here is "}\n\n',
      'data: {"type":"token.delta","delta":"your Python parser."}\n\n',
      'data: {"type":"artifact.ready","artifact":{"id":"art_1","kind":"code","title":"parser.py","path":"src/parser.py","language":"python","content":"def parse():\\n    return 42"}}\n\n',
      'data: {"type":"turn.completed","thread_id":"thr_sse_1","refined_title":"Python CSV Parser Script","turn":{"id":"turn_a1","role":"assistant","content":"Here is your Python parser.","created_at":"2026-11-29T14:35:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":420,"artifacts":[{"id":"art_1","kind":"code","title":"parser.py","path":"src/parser.py","language":"python","content":"def parse():\\n    return 42"}]}}\n\n',
      'data: [DONE]\n\n',
    ];

    const sseStream = new ReadableStream({
      start(controller) {
        for (const chunk of sseChunks) {
          controller.enqueue(encoder.encode(chunk));
        }
        controller.close();
      },
    });

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.includes('/api/models')) {
          return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
        }
        if (url.includes('/api/threads')) {
          return Promise.resolve(jsonResponse({ threads: [] }));
        }
        if (url.includes('/api/chat') && init?.method === 'POST') {
          return Promise.resolve(
            new Response(sseStream, {
              status: 200,
              headers: { 'Content-Type': 'text/event-stream' },
            }),
          );
        }
        return Promise.resolve(
          jsonResponse({
            owner_type: 'public',
            owner_id: 'vis_sse',
            quota: {
              turns_used: 0,
              turns_limit: 15,
              threads_used: 0,
              threads_limit: 5,
              window_hours: 24,
            },
          }),
        );
      }),
    );

    render(<HubShell />);
    await waitFor(() => expect(screen.getByTestId('quota-turns')).toBeInTheDocument());

    const input = screen.getByLabelText('Message input');
    fireEvent.change(input, { target: { value: 'write a python csv parser script for me' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    // Assistant response and model/latency stamp appear
    await waitFor(() =>
      expect(screen.getByText('Here is your Python parser.')).toBeInTheDocument(),
    );
    const stamp = screen.getByTestId('turn-model-stamp');
    expect(stamp).toHaveTextContent('Gemini 2.5 Flash');
    expect(stamp).toHaveTextContent(/cloud/i);
    expect(stamp).toHaveTextContent('420ms');

    // Turn-1 title refined in sidebar and quota incremented
    expect(screen.getByText('Python CSV Parser Script')).toBeInTheDocument();
    expect(screen.getByTestId('quota-turns')).toHaveTextContent('1 / 15 turns · 24h');

    // Open Right Workspace Panel and inspect 09 Code artifact
    fireEvent.click(screen.getByRole('button', { name: /Inspect in Workspace Panel/i }));
    const panel = screen.getByLabelText('Workspace panel');
    expect(panel).toHaveTextContent('src/parser.py');
    expect(panel).toHaveTextContent('def parse():');
  });

  it('transitions from Guest Sandbox to Google OAuth on callback hash, preserves merged threads, and supports Sign out', async () => {
    const nowIso = new Date().toISOString();
    let isSignedIn = false;
    window.location.hash = '#access_token=supabase-google-jwt-123&token_type=bearer';

    const mergedThread = {
      id: 'thr_merged_1',
      title: 'Merged Guest Thread',
      agent_id: 'general',
      owner_type: 'oauth',
      owner_id: 'usr_oauth_1',
      is_pinned: false,
      created_at: nowIso,
      updated_at: nowIso,
      turns: [],
    };

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/auth/oauth') && method === 'POST') {
        isSignedIn = true;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              owner_type: 'oauth',
              owner_id: 'usr_oauth_1',
              display_name: 'Taha Shabaan',
              email: 'taha@example.com',
              quota: null,
            }),
            { status: 200 },
          ),
        );
      }

      if (url.includes('/api/auth/logout') && method === 'POST') {
        isSignedIn = false;
        return Promise.resolve(new Response(null, { status: 204 }));
      }

      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          new Response(
            JSON.stringify(
              isSignedIn
                ? {
                    owner_type: 'oauth',
                    owner_id: 'usr_oauth_1',
                    display_name: 'Taha Shabaan',
                    email: 'taha@example.com',
                    quota: null,
                  }
                : {
                    owner_type: 'public',
                    owner_id: 'vis_after_logout',
                    quota: {
                      turns_used: 0,
                      turns_limit: 15,
                      threads_used: 0,
                      threads_limit: 5,
                      window_hours: 24,
                    },
                  },
            ),
            { status: 200 },
          ),
        );
      }

      if (url.includes('/api/threads')) {
        return Promise.resolve(
          new Response(JSON.stringify({ threads: isSignedIn ? [mergedThread] : [] }), { status: 200 }),
        );
      }

      return Promise.resolve(new Response('{}', { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByTestId('auth-tier-pill')).toHaveTextContent('Taha Shabaan');
    });
    expect(screen.getByText('Merged Guest Thread')).toBeInTheDocument();
    expect(screen.queryByTestId('quota-turns')).not.toBeInTheDocument();
    expect(window.location.hash).toBe('');

    const oauthCall = fetchMock.mock.calls.find(([u]) => String(u).includes('/api/auth/oauth'));
    expect(oauthCall).toBeDefined();
    expect(JSON.parse(String((oauthCall?.[1] as RequestInit).body))).toEqual({
      access_token: 'supabase-google-jwt-123',
    });

    fireEvent.click(screen.getByRole('button', { name: /Sign out/i }));

    await waitFor(() => {
      expect(screen.getByTestId('auth-tier-pill')).toHaveTextContent('Guest Sandbox');
    });
    expect(screen.getByTestId('quota-turns')).toHaveTextContent('0 / 15 turns · 24h');
    expect(screen.getByRole('button', { name: /Sign in with Google/i })).toBeInTheDocument();
    expect(screen.queryByText('Merged Guest Thread')).not.toBeInTheDocument();
  });

  it('preserves and displays OAuth callback errors even after Guest Sandbox loads', async () => {
    window.location.hash = '#access_token=bad-jwt';

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/auth/oauth') && method === 'POST') {
        return Promise.resolve(jsonResponse({ detail: 'Invalid JWT signature.' }, 401));
      }
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({
            owner_type: 'public',
            owner_id: 'vis_guest_err',
            quota: { turns_used: 0, turns_limit: 15, threads_used: 0, threads_limit: 5 },
          }),
        );
      }
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      return Promise.resolve(jsonResponse({}));
    });

    vi.stubGlobal('fetch', fetchMock);
    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByTestId('auth-tier-pill')).toHaveTextContent('Guest Sandbox');
    });

    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Invalid JWT signature.');

    fireEvent.click(screen.getByRole('button', { name: /Dismiss authentication error/i }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('surfaces PKCE ?code= callback error instead of silently ignoring it', async () => {
    window.history.replaceState(null, '', '/?code=pkce-code-123');

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({ owner_type: 'public', owner_id: 'vis_pkce', quota: null }),
        );
      }
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      return Promise.resolve(jsonResponse({}));
    });

    vi.stubGlobal('fetch', fetchMock);
    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/PKCE code/i);
    });
    expect(window.location.search).toBe('');
  });

  it('submits active Capability Toggles (Web Search, RAG, Speak) in POST /api/chat', async () => {
    const sseBody =
      'data: {"type":"turn.started","thread_id":"t_cap_1","turn_id":"turn_u1","id_correlation":"cor_1"}\n\n' +
      'data: {"type":"token.delta","delta":"Search + RAG reply"}\n\n' +
      'data: {"type":"turn.completed","thread_id":"t_cap_1","turn":{"id":"turn_a1","role":"assistant","content":"Search + RAG reply","created_at":"2026-11-29T15:00:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":120}}\n\n' +
      'data: [DONE]\n\n';

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({ owner_type: 'public', owner_id: 'vis_cap', quota: null }),
        );
      }
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      if (url.includes('/api/chat')) {
        return Promise.resolve(
          new Response(sseBody, {
            status: 200,
            headers: { 'Content-Type': 'text/event-stream' },
          }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    const trigger = await screen.findByRole('button', {
      name: /Select Cloud or Local LLM Model Profile/i,
    });
    await waitFor(() => {
      expect(trigger).toHaveTextContent('Gemini 2.5 Flash');
    });

    fireEvent.click(screen.getByRole('button', { name: /Web Search/i }));
    fireEvent.click(screen.getByRole('button', { name: /^RAG$/i }));
    fireEvent.click(screen.getByRole('button', { name: /Toggle spoken playback/i }));

    const input = screen.getByLabelText('Message input');
    fireEvent.change(input, { target: { value: 'Latest AI news' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(screen.getByText('Search + RAG reply')).toBeInTheDocument();
    });

    const chatCall = fetchMock.mock.calls.find(([u]) => String(u).includes('/api/chat'));
    expect(chatCall).toBeDefined();
    const chatPayload = JSON.parse(String((chatCall?.[1] as RequestInit).body));
    expect(chatPayload.toggles).toEqual({
      web_search: true,
      rag: true,
      voice_auto_speak: true,
    });
  });

  it('opens Live Voice card, toggles Auto-Speak and Start Listening, loads sample prompt, and closes', async () => {
    vi.stubGlobal(
      'fetch',
      createFetchStub({
        owner_type: 'public',
        owner_id: 'vis_voice',
        quota: null,
      }),
    );

    render(<HubShell />);

    const liveButton = await screen.findByRole('button', { name: /Live/i });
    fireEvent.click(liveButton);

    expect(screen.getByText('AI Voice · Live Sample')).toBeInTheDocument();
    const waveform = screen.getByTestId('live-voice-waveform');
    expect(waveform.children).toHaveLength(12);

    const sampleButtons = screen.getAllByTestId('live-voice-sample');
    expect(sampleButtons).toHaveLength(3);

    const autoSpeakBtn = screen.getByRole('button', { name: /^Auto-Speak$/i });
    fireEvent.click(autoSpeakBtn);
    expect(screen.getByRole('button', { name: /Auto-Speak ON/i })).toBeInTheDocument();

    const listenBtn = screen.getByRole('button', { name: /Start Listening/i });
    fireEvent.click(listenBtn);
    expect(screen.getByText('Listening…')).toBeInTheDocument();

    fireEvent.click(sampleButtons[1]);
    expect(screen.queryByText('AI Voice · Live Sample')).not.toBeInTheDocument();
    expect(screen.queryByText('Listening…')).not.toBeInTheDocument();
    expect((screen.getByLabelText('Message input') as HTMLTextAreaElement).value).toBe(
      'Check weather in Cairo today',
    );

    fireEvent.click(liveButton);
    expect(screen.getByTestId('live-voice-waveform')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close voice panel' }));
    expect(screen.queryByTestId('live-voice-waveform')).not.toBeInTheDocument();
  });

  it('loads editable 03 Sheets rows, edits cells, adds a row, and saves via PUT /api/sheets', async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/models')) {
        return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      }
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({
            owner_type: 'public',
            owner_id: 'vis_sheets_test',
            quota: null,
          }),
        );
      }
      if (url.includes('/api/threads')) {
        return Promise.resolve(jsonResponse({ threads: [] }));
      }
      if (url.includes('/api/sheets') && method === 'GET') {
        return Promise.resolve(
          jsonResponse({
            sheet_name: 'Q4_AI_Hub_Tracker',
            mode: 'sandbox',
            rows: [
              {
                id: 1,
                service: 'Gemini 2.5 Flash',
                category: 'Cloud LLM',
                monthly: '$12',
                status: 'Active',
              },
            ],
          }),
        );
      }
      if (url.includes('/api/sheets') && method === 'PUT') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        return Promise.resolve(
          jsonResponse({
            sheet_name: body.sheet_name ?? 'Q4_AI_Hub_Tracker',
            mode: 'sandbox',
            rows: body.rows ?? [],
          }),
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));

    await waitFor(() => {
      expect(screen.getByDisplayValue('Gemini 2.5 Flash')).toBeInTheDocument();
    });
    expect(screen.getByText(/Demo Sandbox Sheet/i)).toBeInTheDocument();

    const costInput = screen.getByDisplayValue('$12');
    fireEvent.change(costInput, { target: { value: '$18' } });

    fireEvent.click(screen.getByRole('button', { name: /Add sheet row/i }));
    fireEvent.click(screen.getByRole('button', { name: /Save sheet/i }));

    await waitFor(() => {
      const putCall = fetchMock.mock.calls.find(
        ([u, reqInit]) =>
          String(u).includes('/api/sheets') && (reqInit?.method ?? 'GET').toUpperCase() === 'PUT',
      );
      expect(putCall).toBeDefined();
      const sentBody = JSON.parse(String((putCall?.[1] as RequestInit).body));
      expect(sentBody.rows).toHaveLength(2);
      expect(sentBody.rows[0].monthly).toBe('$18');
    });
    expect(screen.getByText(/Saved/i)).toBeInTheDocument();
  });

  it('uploads a PDF in 07 RAG Docs, toggles active status, and passes active document IDs in attachment_ids', async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/models')) {
        return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      }
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({
            owner_type: 'public',
            owner_id: 'vis_rag_test',
            quota: null,
          }),
        );
      }
      if (url.includes('/api/threads')) {
        return Promise.resolve(jsonResponse({ threads: [] }));
      }
      if (url.includes('/api/sheets')) {
        return Promise.resolve(
          jsonResponse({ sheet_name: 'Q4_AI_Hub_Tracker', mode: 'sandbox', rows: [] }),
        );
      }
      if (url.includes('/api/rag/upload') && method === 'POST') {
        return Promise.resolve(
          jsonResponse(
            {
              id: 'rag_doc_1',
              name: 'architecture.pdf',
              pages: 12,
              chunks: 34,
              size: '420 KB',
              status: 'ready',
            },
            201,
          ),
        );
      }
      if (url.includes('/api/chat') && method === 'POST') {
        const sse = [
          'data: {"type":"turn.started","thread_id":"thr_rag_1","turn_id":"turn_1","id_correlation":"cor_1"}\n\n',
          'data: {"type":"token.delta","delta":"Grounded reply"}\n\n',
          'data: {"type":"turn.completed","thread_id":"thr_rag_1","turn":{"id":"turn_1","role":"assistant","content":"Grounded reply","created_at":"2026-11-29T15:00:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":120}}\n\n',
          'data: [DONE]\n\n',
        ].join('');
        return Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: { 'Content-Type': 'text/event-stream' },
          }),
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));
    fireEvent.click(screen.getByRole('button', { name: /07 RAG Docs/i }));

    const fileInput = screen.getByLabelText(/Upload RAG PDF/i) as HTMLInputElement;
    const pdfFile = new File(['%PDF-1.4'], 'architecture.pdf', { type: 'application/pdf' });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(screen.getByText('architecture.pdf')).toBeInTheDocument();
    });
    expect(screen.getByText(/12 pgs · 34 chunks · 420 KB/i)).toBeInTheDocument();

    const input = screen.getByLabelText('Message input');
    fireEvent.change(input, { target: { value: 'Summarize the PDF' } });
    fireEvent.click(screen.getByRole('button', { name: /Send message/i }));

    await waitFor(() => {
      const chatCall = fetchMock.mock.calls.find(([u]) => String(u).includes('/api/chat'));
      expect(chatCall).toBeDefined();
      const body = JSON.parse(String((chatCall?.[1] as RequestInit).body));
      expect(body.attachment_ids).toEqual(['rag_doc_1']);
      expect(body.toggles.rag).toBe(true);
    });

    // Mute the document and verify attachment_ids is empty on next turn
    fireEvent.click(screen.getByRole('button', { name: /Active/i }));
    expect(screen.getByRole('button', { name: /Muted/i })).toBeInTheDocument();

    fireEvent.change(input, { target: { value: 'Follow-up without RAG' } });
    fireEvent.click(screen.getByRole('button', { name: /Send message/i }));

    await waitFor(() => {
      const chatCalls = fetchMock.mock.calls.filter(([u]) => String(u).includes('/api/chat'));
      expect(chatCalls).toHaveLength(2);
      const secondBody = JSON.parse(String((chatCalls[1]?.[1] as RequestInit).body));
      expect(secondBody.attachment_ids).toEqual([]);
    });
  });

  it('binds 09 Code tab dynamically to turn.artifacts with multi-file tabs and sandboxed iframe for preview:// artifacts', async () => {
    const codeArtifact = {
      id: 'art_code_1',
      kind: 'code',
      title: 'App.tsx',
      path: 'src/App.tsx',
      language: 'tsx',
      content: 'export function App() { return <h1>Hello Hub</h1>; }',
    };
    const previewArtifact = {
      id: 'art_prev_1',
      kind: 'code',
      title: 'Live Preview',
      path: 'preview://app',
      language: 'html',
      content: '<h1>Hello Hub</h1>',
    };

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/models')) {
        return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      }
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(
          jsonResponse({ owner_type: 'public', owner_id: 'vis_code_test', quota: null }),
        );
      }
      if (url.includes('/api/threads')) {
        return Promise.resolve(jsonResponse({ threads: [] }));
      }
      if (url.includes('/api/sheets')) {
        return Promise.resolve(
          jsonResponse({ sheet_name: 'Q4_AI_Hub_Tracker', mode: 'sandbox', rows: [] }),
        );
      }
      if (url.includes('/api/chat') && method === 'POST') {
        const sse = [
          'data: {"type":"turn.started","thread_id":"thr_code_1","turn_id":"turn_code_1","id_correlation":"cor_c1"}\n\n',
          'data: {"type":"token.delta","delta":"Generated component"}\n\n',
          `data: ${JSON.stringify({ type: 'artifact.ready', artifact: codeArtifact })}\n\n`,
          `data: ${JSON.stringify({ type: 'artifact.ready', artifact: previewArtifact })}\n\n`,
          `data: ${JSON.stringify({
            type: 'turn.completed',
            thread_id: 'thr_code_1',
            turn: {
              id: 'turn_code_1',
              role: 'assistant',
              content: 'Generated component',
              created_at: '2026-11-29T15:00:00Z',
              model_id: 'gemini-2.5-flash',
              model_name: 'Gemini 2.5 Flash',
              model_tier: 'cloud',
              latency_ms: 150,
              artifacts: [codeArtifact, previewArtifact],
            },
          })}\n\n`,
          'data: [DONE]\n\n',
        ].join('');
        return Promise.resolve(
          new Response(sse, {
            status: 200,
            headers: { 'Content-Type': 'text/event-stream' },
          }),
        );
      }
      return Promise.resolve(new Response('{}', { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    await screen.findByText('Gemini 2.5 Flash');

    const input = screen.getByLabelText('Message input');
    fireEvent.change(input, { target: { value: 'Build a hello component' } });
    fireEvent.click(screen.getByRole('button', { name: /Send message/i }));

    await waitFor(() => {
      expect(screen.getByText('Generated component')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));
    fireEvent.click(screen.getByRole('button', { name: /09 Code/i }));

    expect(screen.getByRole('button', { name: /App\.tsx/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Live Preview/i })).toBeInTheDocument();
    expect(screen.getByText(/export function App\(\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Live Preview/i }));
    const iframe = screen.getByTitle('Live Preview') as HTMLIFrameElement;
    expect(iframe).toBeInTheDocument();
    expect(iframe.getAttribute('sandbox')).toBe('allow-scripts');
    expect(iframe.getAttribute('srcdoc')).toBe('<h1>Hello Hub</h1>');
  });

  it('captures browser geolocation for Weather (01) and sends location in POST /api/chat', async () => {
    const getCurrentPositionMock = vi.fn((success: PositionCallback) => {
      success({
        coords: {
          latitude: 30.0444,
          longitude: 31.2357,
          accuracy: 10,
          altitude: null,
          altitudeAccuracy: null,
          heading: null,
          speed: null,
          toJSON: () => ({}),
        },
        timestamp: Date.now(),
        toJSON: () => ({}),
      });
    });
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition: getCurrentPositionMock },
    });

    const sseBody =
      'data: {"type":"turn.started","thread_id":"t_geo_1","turn_id":"turn_u1","id_correlation":"cor_geo"}\n\n' +
      'data: {"type":"token.delta","delta":"Cairo is 27C and sunny."}\n\n' +
      'data: {"type":"turn.completed","thread_id":"t_geo_1","turn":{"id":"turn_a1","role":"assistant","content":"Cairo is 27C and sunny.","created_at":"2026-11-29T15:00:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":100}}\n\n' +
      'data: [DONE]\n\n';

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ owner_type: 'public', owner_id: 'vis_geo', quota: null }));
      }
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      if (url.includes('/api/chat')) {
        return Promise.resolve(
          new Response(sseBody, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    const plusBtn = await screen.findByRole('button', { name: /Choose Specialized Agent/i });
    fireEvent.click(plusBtn);
    fireEvent.click(screen.getByText(/01 · Weather/i));

    const gpsBtn = screen.getByRole('button', { name: /Use browser GPS location/i });
    fireEvent.click(gpsBtn);

    expect(getCurrentPositionMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/30\.04, 31\.24/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Message input'), {
      target: { value: 'Forecast near me' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(screen.getByText('Cairo is 27C and sunny.')).toBeInTheDocument();
    });

    const chatCall = fetchMock.mock.calls.find(([u]) => String(u).includes('/api/chat'));
    const chatPayload = JSON.parse(String((chatCall?.[1] as RequestInit).body));
    expect(chatPayload.location).toEqual({ latitude: 30.0444, longitude: 31.2357 });
  });

  it('uploads a meal image for Food Vision (04), shows preview chip, and sends attachment_ids in POST /api/chat', async () => {
    const sseBody =
      'data: {"type":"turn.started","thread_id":"t_food_1","turn_id":"turn_u1","id_correlation":"cor_food"}\n\n' +
      'data: {"type":"token.delta","delta":"Estimated 410 kcal for salad."}\n\n' +
      'data: {"type":"turn.completed","thread_id":"t_food_1","turn":{"id":"turn_a1","role":"assistant","content":"Estimated 410 kcal for salad.","created_at":"2026-11-29T15:00:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":110}}\n\n' +
      'data: [DONE]\n\n';

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ owner_type: 'public', owner_id: 'vis_food', quota: null }));
      }
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      if (url.includes('/api/upload')) {
        return Promise.resolve(
          jsonResponse(
            {
              id: 'att_food_1',
              filename: 'salad.png',
              mime_type: 'image/png',
              size_bytes: 128,
              url: 'data:image/png;base64,abc',
            },
            201,
          ),
        );
      }
      if (url.includes('/api/chat')) {
        return Promise.resolve(
          new Response(sseBody, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    const plusBtn = await screen.findByRole('button', { name: /Choose Specialized Agent/i });
    fireEvent.click(plusBtn);
    fireEvent.click(screen.getByText(/04 · Food Photo Vision/i));

    const fileInput = screen.getByLabelText('Upload meal image') as HTMLInputElement;
    const file = new File(['png-bytes'], 'salad.png', { type: 'image/png' });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText('salad.png')).toBeInTheDocument();
    });
    const previewImg = screen.getByAltText('salad.png') as HTMLImageElement;
    expect(previewImg.src).toContain('data:image/png;base64,abc');

    fireEvent.change(screen.getByLabelText('Message input'), {
      target: { value: 'Estimate calories' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(screen.getByText('Estimated 410 kcal for salad.')).toBeInTheDocument();
    });

    const chatCall = fetchMock.mock.calls.find(([u]) => String(u).includes('/api/chat'));
    const chatPayload = JSON.parse(String((chatCall?.[1] as RequestInit).body));
    expect(chatPayload.attachment_ids).toEqual(['att_food_1']);
    expect(screen.queryByText('salad.png')).not.toBeInTheDocument();
  });

  it('records browser audio via MediaRecorder, transcribes via POST /api/voice/transcribe, and speaks reply when Auto-Speak is ON', async () => {
    const stopTrackMock = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: stopTrackMock }],
        }),
      },
    });

    class MockMediaRecorder {
      ondataavailable: ((event: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      mimeType = 'audio/webm';
      start() {}
      stop() {
        this.ondataavailable?.({ data: new Blob(['audio-bytes'], { type: 'audio/webm' }) });
        this.onstop?.();
      }
    }
    vi.stubGlobal('MediaRecorder', MockMediaRecorder);

    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: { speak: speakMock, cancel: cancelMock },
    });
    class MockUtterance {
      text: string;
      constructor(text: string) {
        this.text = text;
      }
    }
    vi.stubGlobal('SpeechSynthesisUtterance', MockUtterance);

    const sseBody =
      'data: {"type":"turn.started","thread_id":"t_voice_1","turn_id":"turn_u1","id_correlation":"cor_v"}\n\n' +
      'data: {"type":"token.delta","delta":"Alexandria is 24C and breezy."}\n\n' +
      'data: {"type":"turn.completed","thread_id":"t_voice_1","turn":{"id":"turn_a1","role":"assistant","content":"Alexandria is 24C and breezy.","created_at":"2026-11-29T15:00:00Z","model_id":"gemini-2.5-flash","model_name":"Gemini 2.5 Flash","model_tier":"cloud","latency_ms":95}}\n\n' +
      'data: [DONE]\n\n';

    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/models')) return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
      if (url.includes('/api/auth/me')) {
        return Promise.resolve(jsonResponse({ owner_type: 'public', owner_id: 'vis_v', quota: null }));
      }
      if (url.includes('/api/threads')) return Promise.resolve(jsonResponse({ threads: [] }));
      if (url.includes('/api/voice/transcribe')) {
        return Promise.resolve(jsonResponse({ transcript: 'What is the weather in Alexandria?' }));
      }
      if (url.includes('/api/chat')) {
        return Promise.resolve(
          new Response(sseBody, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    const liveButton = await screen.findByRole('button', { name: /Live/i });
    fireEvent.click(liveButton);
    fireEvent.click(screen.getByRole('button', { name: /^Auto-Speak$/i }));
    fireEvent.click(screen.getByRole('button', { name: /Start Listening/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Stop Listening/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Stop Listening/i }));

    await waitFor(() => {
      expect((screen.getByLabelText('Message input') as HTMLTextAreaElement).value).toBe(
        'What is the weather in Alexandria?',
      );
    });
    expect(stopTrackMock).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(screen.getByText('Alexandria is 24C and breezy.')).toBeInTheDocument();
    });
    expect(speakMock).toHaveBeenCalledTimes(1);
    expect((speakMock.mock.calls[0][0] as MockUtterance).text).toBe(
      'Alexandria is 24C and breezy.',
    );
  });

  it('reads ?theme=editorial from URL query param and syncs ?theme= on toggle', async () => {
    window.history.replaceState({}, '', '/?theme=editorial');
    vi.stubGlobal(
      'fetch',
      createFetchStub({
        owner_type: 'public',
        owner_id: 'vis_url_theme',
        quota: null,
      }),
    );

    render(<HubShell />);
    expect(screen.getByTestId('hub-shell')).toHaveAttribute('data-theme-mode', 'light');

    fireEvent.click(screen.getByRole('button', { name: /Switch to Slate dark theme/i }));
    expect(screen.getByTestId('hub-shell')).toHaveAttribute('data-theme-mode', 'dark');
    expect(window.location.search).toContain('theme=slate');

    window.history.replaceState({}, '', '/');
  });

  it('triggers vision guardrail banner when an image is attached on a non-vision model', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/auth/me')) {
          return new Response(
            JSON.stringify({ owner_type: 'public', owner_id: 'vis_attach_guardrail', quota: null }),
            { status: 200 },
          );
        }
        if (url.includes('/api/threads')) {
          return new Response(JSON.stringify({ threads: [] }), { status: 200 });
        }
        if (url.includes('/api/models')) {
          return new Response(JSON.stringify(DEFAULT_MODELS_PAYLOAD), { status: 200 });
        }
        if (url.endsWith('/api/upload')) {
          return new Response(
            JSON.stringify({
              id: 'att_img_guardrail',
              filename: 'chart.png',
              mime_type: 'image/png',
              size_bytes: 128,
              url: 'data:image/png;base64,iVBORw0KGgo=',
            }),
            { status: 201 },
          );
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }),
    );

    render(<HubShell />);
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: /Select Cloud or Local LLM Model Profile/i }),
      ).toBeInTheDocument(),
    );

    // Switch to Food agent to upload an image attachment, then switch back to General Assistant
    fireEvent.click(screen.getByRole('button', { name: /Choose Specialized Agent/i }));
    fireEvent.click(screen.getByRole('menuitem', { name: /04 · Food Photo Vision/i }));

    const fileInput = screen.getByLabelText('Upload meal image') as HTMLInputElement;
    const imgFile = new File(['png-bytes'], 'chart.png', { type: 'image/png' });
    fireEvent.change(fileInput, { target: { files: [imgFile] } });

    await waitFor(() => {
      expect(screen.getByText('chart.png')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Choose Specialized Agent/i }));
    fireEvent.click(screen.getByRole('menuitem', { name: /General Assistant/i }));

    // Switch to non-vision local model qwen2.5:14b while General Assistant is active
    fireEvent.click(
      screen.getByRole('button', { name: /Select Cloud or Local LLM Model Profile/i }),
    );
    fireEvent.click(screen.getByRole('button', { name: /qwen2\.5:14b/i }));

    await waitFor(() => {
      expect(screen.getByTestId('guardrail-banner')).toHaveTextContent(/vision/i);
    });
  });

  it('buckets Previous 7 Days strictly within 7 days and puts >7 day threads in Older', async () => {
    const now = Date.now();
    const threeDaysAgo = new Date(now - 3 * 24 * 60 * 60 * 1000).toISOString();
    const tenDaysAgo = new Date(now - 10 * 24 * 60 * 60 * 1000).toISOString();

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/auth/me')) {
          return jsonResponse({ owner_type: 'public', owner_id: 'vis_buckets', quota: null });
        }
        if (url.includes('/api/models')) {
          return jsonResponse(DEFAULT_MODELS_PAYLOAD);
        }
        if (url.includes('/api/threads')) {
          return jsonResponse({
            threads: [
              {
                id: 'thread_recent',
                title: 'Recent 3d chat',
                is_title_custom: false,
                agent_id: 'general',
                owner_type: 'public',
                owner_id: 'vis_buckets',
                is_pinned: false,
                created_at: threeDaysAgo,
                updated_at: threeDaysAgo,
                turns: [],
              },
              {
                id: 'thread_old',
                title: 'Older 10d chat',
                is_title_custom: false,
                agent_id: 'general',
                owner_type: 'public',
                owner_id: 'vis_buckets',
                is_pinned: false,
                created_at: tenDaysAgo,
                updated_at: tenDaysAgo,
                turns: [],
              },
            ],
          });
        }
        return jsonResponse({});
      }),
    );

    render(<HubShell />);
    await waitFor(() => expect(screen.getByText('Recent 3d chat')).toBeInTheDocument());

    const prevSection = screen.getByLabelText('Previous 7 Days threads');
    const olderSection = screen.getByLabelText('Older threads');
    expect(prevSection).toHaveTextContent('Recent 3d chat');
    expect(prevSection).not.toHaveTextContent('Older 10d chat');
    expect(olderSection).toHaveTextContent('Older 10d chat');
  });
});
