import { apiRequest } from './client';
import {
  mapThreadDto,
  type ThreadDto,
  type ThreadsListResponseDto,
  type ThreadUpdateRequestDto,
} from '../types/api';
import type { AgentId, ThreadRecord } from '../types/domain';

export async function fetchThreads(query?: string): Promise<ThreadRecord[]> {
  const params = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : '';
  const dto = await apiRequest<ThreadsListResponseDto>(`/api/threads${params}`, { method: 'GET' });
  return (dto?.threads ?? []).map(mapThreadDto);
}

export async function createThread(agentId: AgentId, title?: string): Promise<ThreadRecord> {
  const dto = await apiRequest<ThreadDto>('/api/threads', {
    method: 'POST',
    body: { agent_id: agentId, ...(title ? { title } : {}) },
  });
  return mapThreadDto(dto);
}

export async function fetchThreadById(threadId: string): Promise<ThreadRecord> {
  const dto = await apiRequest<ThreadDto>(`/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'GET',
  });
  return mapThreadDto(dto);
}

export async function updateThread(
  threadId: string,
  patch: ThreadUpdateRequestDto,
): Promise<ThreadRecord> {
  const dto = await apiRequest<ThreadDto>(`/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'PATCH',
    body: patch,
  });
  return mapThreadDto(dto);
}

export async function deleteThread(threadId: string): Promise<void> {
  await apiRequest<void>(`/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'DELETE',
  });
}
