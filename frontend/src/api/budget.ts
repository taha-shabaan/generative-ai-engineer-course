import { mapBudgetSnapshotDto, type BudgetSnapshotDto } from '../types/api';
import type { BudgetSnapshot } from '../types/domain';
import { apiRequest } from './client';

export async function fetchBudgetSnapshot(): Promise<BudgetSnapshot> {
  const dto = await apiRequest<BudgetSnapshotDto>('/api/budget');
  return mapBudgetSnapshotDto(dto);
}
