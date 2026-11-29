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
    fireEvent.click(screen.getByRole('menuitem', { name: /09 · Coding & Artifacts/i }));

    expect(screen.getByTestId('active-agent-label')).toHaveTextContent('Coding & Artifacts');
    expect(screen.queryByTestId('agent-lock-indicator')).not.toBeInTheDocument();
    expect(screen.queryByText('Forecast for Cairo?')).not.toBeInTheDocument();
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
});
