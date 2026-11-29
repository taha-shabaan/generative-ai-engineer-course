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
});
