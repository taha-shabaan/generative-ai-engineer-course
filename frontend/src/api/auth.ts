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

export function extractOAuthAccessTokenFromHash(hash: string): string | null {
  if (!hash || !hash.startsWith('#')) {
    return null;
  }
  const params = new URLSearchParams(hash.slice(1));
  const token = params.get('access_token');
  return token && token.trim() ? token.trim() : null;
}

export function buildSupabaseGoogleOAuthUrl(supabaseUrl: string, redirectTo: string): string {
  const base = supabaseUrl.replace(/\/+$/, '');
  const query = new URLSearchParams({
    provider: 'google',
    redirect_to: redirectTo,
  });
  return `${base}/auth/v1/authorize?${query.toString()}`;
}
