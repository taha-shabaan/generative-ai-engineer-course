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
});
