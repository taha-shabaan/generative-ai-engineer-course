import { apiRequest } from './client';
import {
  mapAuthMeDto,
  mapWorkspaceOAuthConnectDto,
  mapWorkspaceOAuthStatusDto,
  type AuthMeDto,
  type WorkspaceOAuthConnectDto,
  type WorkspaceOAuthStatusDto,
} from '../types/api';
import type { VisitorIdentity, WorkspaceOAuthConnect, WorkspaceOAuthStatus } from '../types/domain';

export async function fetchAuthMe(): Promise<VisitorIdentity> {
  const dto = await apiRequest<AuthMeDto>('/api/auth/me', { method: 'GET' });
  return mapAuthMeDto(dto);
}

export async function signInWithGoogleToken(accessToken: string): Promise<VisitorIdentity> {
  const dto = await apiRequest<AuthMeDto>('/api/auth/oauth', {
    method: 'POST',
    body: { access_token: accessToken },
  });
  return mapAuthMeDto(dto);
}

export async function logoutUser(): Promise<void> {
  await apiRequest<void>('/api/auth/logout', { method: 'POST' });
}

export async function connectGoogleWorkspace(redirectUri?: string): Promise<WorkspaceOAuthConnect> {
  const dto = await apiRequest<WorkspaceOAuthConnectDto>('/api/workspace/oauth/connect', {
    method: 'POST',
    body: redirectUri ? { redirect_uri: redirectUri } : {},
  });
  return mapWorkspaceOAuthConnectDto(dto);
}

export async function completeGoogleWorkspaceCallback(
  code: string,
  state: string,
  redirectUri?: string,
): Promise<WorkspaceOAuthStatus> {
  const dto = await apiRequest<WorkspaceOAuthStatusDto>('/api/workspace/oauth/callback', {
    method: 'POST',
    body: {
      code,
      state,
      ...(redirectUri ? { redirect_uri: redirectUri } : {}),
    },
  });
  return mapWorkspaceOAuthStatusDto(dto);
}

export async function disconnectGoogleWorkspace(): Promise<WorkspaceOAuthStatus> {
  const dto = await apiRequest<WorkspaceOAuthStatusDto>('/api/workspace/oauth/disconnect', {
    method: 'POST',
    body: {},
  });
  return mapWorkspaceOAuthStatusDto(dto);
}

export interface OAuthCallbackParams {
  accessToken: string | null;
  workspaceCode?: string | null;
  workspaceState?: string | null;
  error: string | null;
  hasCallbackParams: boolean;
}

export function extractOAuthAccessTokenFromHash(hash: string): string | null {
  if (!hash || !hash.startsWith('#')) {
    return null;
  }
  const params = new URLSearchParams(hash.slice(1));
  const token = params.get('access_token');
  return token && token.trim() ? token.trim() : null;
}

export function extractOAuthCallbackFromUrl(hash: string, search: string): OAuthCallbackParams {
  const hashParams = hash && hash.startsWith('#') ? new URLSearchParams(hash.slice(1)) : new URLSearchParams();
  const searchParams = search && search.startsWith('?') ? new URLSearchParams(search.slice(1)) : new URLSearchParams();

  const rawError =
    hashParams.get('error_description') ||
    hashParams.get('error') ||
    searchParams.get('error_description') ||
    searchParams.get('error');
  if (rawError && rawError.trim()) {
    return { accessToken: null, error: rawError.trim(), hasCallbackParams: true };
  }

  const token = hashParams.get('access_token');
  if (token && token.trim()) {
    return { accessToken: token.trim(), error: null, hasCallbackParams: true };
  }

  const code = searchParams.get('code');
  const state = searchParams.get('state');
  if (code && code.trim() && state && state.trim()) {
    return {
      accessToken: null,
      workspaceCode: code.trim(),
      workspaceState: state.trim(),
      error: null,
      hasCallbackParams: true,
    };
  }
  if (code && code.trim()) {
    return {
      accessToken: null,
      error: 'Google OAuth returned a PKCE code (?code=), but implicit #access_token flow is required.',
      hasCallbackParams: true,
    };
  }

  return { accessToken: null, error: null, hasCallbackParams: false };
}

export function buildSupabaseGoogleOAuthUrl(supabaseUrl: string, redirectTo: string): string {
  const base = supabaseUrl.replace(/\/+$/, '');
  const query = new URLSearchParams({
    provider: 'google',
    redirect_to: redirectTo,
  });
  return `${base}/auth/v1/authorize?${query.toString()}`;
}
