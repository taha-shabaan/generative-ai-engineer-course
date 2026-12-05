import type { BudgetSnapshotDto } from '../types/api';
import { apiRequest } from './client';

export function fetchBudgetSnapshot(): Promise<BudgetSnapshotDto> {
  return apiRequest<BudgetSnapshotDto>('/api/budget');
}
