import { apiRequest } from './client';
import { mapAuthMeDto, type AuthMeDto } from '../types/api';
import type { VisitorIdentity } from '../types/domain';

export async function fetchAuthMe(): Promise<VisitorIdentity> {
  const dto = await apiRequest<AuthMeDto>('/api/auth/me', { method: 'GET' });
  return mapAuthMeDto(dto);
}

export async function logoutUser(): Promise<void> {
  await apiRequest<void>('/api/auth/logout', { method: 'POST' });
}
