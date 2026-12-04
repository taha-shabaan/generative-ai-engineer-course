import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { mapAuthMeDto } from '../../types/api';
import { useVisitorSession, type AuthApiAdapter } from '../useVisitorSession';

describe('Google Workspace OAuth in useVisitorSession', () => {
  it('maps workspace_connected and workspace_scopes in mapAuthMeDto', () => {
    const mapped = mapAuthMeDto({
      owner_type: 'oauth',
      owner_id: 'user-1',
      display_name: 'Alice',
      email: 'alice@example.com',
      workspace_connected: true,
      workspace_scopes: ['https://www.googleapis.com/auth/spreadsheets'],
      quota: null,
    });

    expect(mapped.workspaceConnected).toBe(true);
    expect(mapped.workspaceScopes).toEqual(['https://www.googleapis.com/auth/spreadsheets']);
  });

  it('connects, handles callback, and disconnects Google Workspace without losing session', async () => {
    window.history.replaceState(null, '', '/?code=ws-code-1&state=ws-state-1');

    const completeGoogleWorkspaceCallback = vi.fn().mockResolvedValue({
      connected: true,
      mode: 'oauth',
      can_connect: true,
      scopes: ['https://www.googleapis.com/auth/gmail.readonly'],
      expires_at: null,
      connected_email: 'alice@example.com',
    });
    const disconnectGoogleWorkspace = vi.fn().mockResolvedValue({
      connected: false,
      mode: 'sandbox',
      can_connect: true,
      scopes: [],
      expires_at: null,
      connected_email: null,
    });
    const fetchAuthMe = vi
      .fn()
      .mockResolvedValueOnce({
        ownerType: 'oauth',
        ownerId: 'user-1',
        displayName: 'Alice',
        email: 'alice@example.com',
        workspaceConnected: true,
        workspaceScopes: ['https://www.googleapis.com/auth/gmail.readonly'],
        quota: null,
      });

    const authApi: AuthApiAdapter = {
      fetchAuthMe,
      signInWithGoogleToken: vi.fn(),
      logoutUser: vi.fn(),
      extractOAuthAccessTokenFromHash: () => null,
      buildSupabaseGoogleOAuthUrl: vi.fn(),
      connectGoogleWorkspace: vi.fn().mockResolvedValue({
        auth_url: 'https://accounts.google.com/o/oauth2/v2/auth?state=s1',
        state: 's1',
      }),
      completeGoogleWorkspaceCallback,
      disconnectGoogleWorkspace,
    };

    const { result } = renderHook(() => useVisitorSession({ authApi }));

    await waitFor(() => {
      expect(result.current.identity?.workspaceConnected).toBe(true);
    });

    expect(completeGoogleWorkspaceCallback).toHaveBeenCalledWith(
      'ws-code-1',
      'ws-state-1',
      expect.any(String),
    );
    expect(window.location.search).toBe('');

    await act(async () => {
      await result.current.handleDisconnectWorkspace();
    });

    expect(disconnectGoogleWorkspace).toHaveBeenCalledTimes(1);
    expect(result.current.identity?.workspaceConnected).toBe(false);
    expect(result.current.identity?.ownerType).toBe('oauth');
  });
});
