import { apiRequest } from './client';
import type { SheetsWorkspaceDto } from '../types/api';
import type { SheetRow } from '../types/domain';

export async function fetchSheetsWorkspace(): Promise<SheetsWorkspaceDto> {
  return apiRequest<SheetsWorkspaceDto>('/api/sheets');
}

export async function saveSheetsWorkspace(
  sheetName: string,
  rows: SheetRow[],
): Promise<SheetsWorkspaceDto> {
  return apiRequest<SheetsWorkspaceDto>('/api/sheets', {
    method: 'PUT',
    body: { sheet_name: sheetName, rows },
  });
}
