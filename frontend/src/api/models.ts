import { apiRequest } from './client';
import {
  mapModelProfileDto,
  type ModelsCatalog,
  type ModelsResponseDto,
} from '../types/api';

function toCatalog(dto: ModelsResponseDto): ModelsCatalog {
  return {
    cloud: dto.cloud.map(mapModelProfileDto),
    local: dto.local.map(mapModelProfileDto),
    localRuntime: {
      status: dto.local_runtime.status,
      engine: dto.local_runtime.engine,
      cachedAt: dto.local_runtime.cached_at,
    },
  };
}

export async function fetchModels(options?: { refresh?: boolean }): Promise<ModelsCatalog> {
  const query = options?.refresh ? '?refresh=true' : '';
  const dto = await apiRequest<ModelsResponseDto>(`/api/models${query}`, { method: 'GET' });
  return toCatalog(dto);
}

export async function refreshLocalModels(): Promise<ModelsCatalog> {
  const dto = await apiRequest<ModelsResponseDto>('/api/models/refresh', { method: 'POST' });
  return toCatalog(dto);
}
