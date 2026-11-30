import { apiRequest } from './client';
import { mapAuthMeDto, type AuthMeDto } from '../types/api';
import type { VisitorIdentity } from '../types/domain';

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

export interface OAuthCallbackParams {
  accessToken: string | null;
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
