import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { HubShell } from '../HubShell';

describe('HubShell', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('bootstraps GET /api/auth/me with credentials and renders Guest Sandbox quota without Always-On Capabilities', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          owner_type: 'public',
          owner_id: 'vis_abc123',
          quota: {
            turns_used: 2,
            turns_limit: 15,
            threads_used: 1,
            threads_limit: 5,
            window_hours: 24,
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    vi.stubGlobal('fetch', fetchMock);

    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toHaveTextContent('2 / 15 turns · 24h');
    });
    expect(screen.getByTestId('quota-threads')).toHaveTextContent('1 / 5 threads');
    expect(screen.queryByText(/Always-On Capabilities/i)).not.toBeInTheDocument();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe('include');
  });

  it('toggles between Slate dark and Editorial light themes with localStorage persistence', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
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
          { status: 200 },
        ),
      ),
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
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            owner_type: 'public',
            owner_id: 'vis_panel_test',
            quota: null,
          }),
          { status: 200 },
        ),
      ),
    );

    render(<HubShell />);
    expect(screen.queryByLabelText('Workspace panel')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));
    expect(screen.getByLabelText('Workspace panel')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /07 RAG Docs/i }));
    expect(screen.getByText(/07 · RAG Document Index/i)).toBeInTheDocument();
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
