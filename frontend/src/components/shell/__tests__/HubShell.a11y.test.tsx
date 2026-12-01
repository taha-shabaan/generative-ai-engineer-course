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
  ],
  local: [],
  local_runtime: {
    status: 'offline',
    engine: 'ollama',
    cached_at: '2026-11-29T14:30:00Z',
  },
};

function stubBootstrapFetch() {
  return vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.includes('/api/models')) {
      return Promise.resolve(jsonResponse(DEFAULT_MODELS_PAYLOAD));
    }
    if (url.includes('/api/threads')) {
      return Promise.resolve(jsonResponse({ threads: [] }));
    }
    if (url.includes('/api/sheets')) {
      return Promise.resolve(
        jsonResponse({ sheet_name: 'Q4_AI_Hub_Tracker', mode: 'sandbox', rows: [] }),
      );
    }
    return Promise.resolve(
      jsonResponse({
        owner_type: 'public',
        owner_id: 'vis_a11y_test',
        quota: {
          turns_used: 0,
          turns_limit: 15,
          threads_used: 0,
          threads_limit: 5,
          window_hours: 24,
        },
      }),
    );
  });
}

describe('HubShell accessibility & responsive behavior', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.stubGlobal('fetch', stubBootstrapFetch());
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('closes Specialized Agent menu, Live Voice dialog, mobile sidebar, and workspace panel on Escape and restores focus', async () => {
    render(<HubShell />);
    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toBeInTheDocument();
    });

    // 1. Specialized Agent menu
    const agentTrigger = screen.getByRole('button', { name: /Choose Specialized Agent/i });
    agentTrigger.focus();
    fireEvent.click(agentTrigger);
    expect(screen.getByRole('menu', { name: /Specialized Agent selector/i })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(
      screen.queryByRole('menu', { name: /Specialized Agent selector/i }),
    ).not.toBeInTheDocument();
    expect(document.activeElement).toBe(agentTrigger);

    // 2. Live Voice dialog
    const liveVoiceTrigger = screen.getByRole('button', { name: /Toggle Live Voice panel/i });
    liveVoiceTrigger.focus();
    fireEvent.click(liveVoiceTrigger);
    expect(screen.getByRole('dialog', { name: /Live Voice/i })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: /Live Voice/i })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(liveVoiceTrigger);

    // 3. Mobile sidebar drawer
    const openSidebarBtn = screen.getByRole('button', { name: /Open sidebar/i });
    openSidebarBtn.focus();
    fireEvent.click(openSidebarBtn);
    const sidebar = screen.getByRole('complementary', { name: /Thread history sidebar/i });
    expect(sidebar.className).toContain('translate-x-0');

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(sidebar.className).toContain('-translate-x-full');
    expect(document.activeElement).toBe(openSidebarBtn);

    // 4. Right workspace panel
    const openWorkspaceBtn = screen.getByRole('button', { name: /Open workspace panel/i });
    openWorkspaceBtn.focus();
    fireEvent.click(openWorkspaceBtn);
    expect(screen.getByRole('complementary', { name: /Workspace panel/i })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(
      screen.queryByRole('complementary', { name: /Workspace panel/i }),
    ).not.toBeInTheDocument();
    expect(document.activeElement).toBe(openWorkspaceBtn);
  });

  it('traps Tab and Shift+Tab focus inside the mobile sidebar drawer when open', async () => {
    render(<HubShell />);
    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toBeInTheDocument();
    });

    const openSidebarBtn = screen.getByRole('button', { name: /Open sidebar/i });
    fireEvent.click(openSidebarBtn);

    const sidebar = screen.getByRole('complementary', { name: /Thread history sidebar/i });
    expect(sidebar.contains(document.activeElement)).toBe(true);

    const focusables = Array.from(
      sidebar.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
      ),
    );
    expect(focusables.length).toBeGreaterThanOrEqual(2);

    const first = focusables[0];
    const last = focusables[focusables.length - 1];

    last.focus();
    expect(document.activeElement).toBe(last);
    fireEvent.keyDown(document, { key: 'Tab' });
    expect(document.activeElement).toBe(first);

    first.focus();
    expect(document.activeElement).toBe(first);
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(last);
  });

  it('exposes semantic landmarks and accessible aria-labels on icon-only and responsive controls', async () => {
    render(<HubShell />);
    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toBeInTheDocument();
    });

    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(screen.getByRole('complementary', { name: /Thread history sidebar/i })).toBeInTheDocument();

    expect(screen.getByRole('button', { name: /Open sidebar/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Close sidebar/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Switch to Editorial light theme/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Open workspace panel/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Choose Specialized Agent/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Toggle spoken playback on replies/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Toggle Live Voice panel/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Send message/i })).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: /Message input/i })).toBeInTheDocument();
    expect(screen.getByRole('searchbox', { name: /Search threads/i })).toBeInTheDocument();
  });

  it('uses responsive drawer + overlay classes for mobile/tablet and 3-column static layout for desktop', async () => {
    render(<HubShell />);
    await waitFor(() => {
      expect(screen.getByTestId('quota-turns')).toBeInTheDocument();
    });

    // Root shell uses dynamic mobile viewport height (h-dvh)
    const hubShell = screen.getByTestId('hub-shell');
    expect(hubShell.className).toContain('h-dvh');

    // Left sidebar: fixed drawer on <lg (375px / 768px), static 288px column on >=lg (1024px+)
    const sidebar = screen.getByRole('complementary', { name: /Thread history sidebar/i });
    expect(sidebar.className).toContain('fixed');
    expect(sidebar.className).toContain('w-[288px]');
    expect(sidebar.className).toContain('lg:static');
    expect(sidebar.className).toContain('lg:translate-x-0');

    // Right workspace panel: fixed drawer + overlay on <xl (375px / 768px / 1024px), static 390px column on >=xl (1280px+)
    fireEvent.click(screen.getByRole('button', { name: /Open workspace panel/i }));
    const workspacePanel = screen.getByRole('complementary', { name: /Workspace panel/i });
    expect(workspacePanel.className).toContain('fixed');
    expect(workspacePanel.className).toContain('max-w-[390px]');
    expect(workspacePanel.className).toContain('xl:static');
    expect(workspacePanel.className).toContain('xl:w-[390px]');

    const workspaceOverlay = screen.getByRole('button', { name: /Close workspace overlay/i });
    expect(workspaceOverlay.className).toContain('xl:hidden');

    fireEvent.click(workspaceOverlay);
    expect(
      screen.queryByRole('complementary', { name: /Workspace panel/i }),
    ).not.toBeInTheDocument();
  });
});
