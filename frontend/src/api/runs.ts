import { ApiError, apiRequest } from './client';
import type { RunDetailDto } from '../types/api';

export interface PollRunOptions {
  intervalMs?: number;
  maxAttempts?: number;
  signal?: AbortSignal;
  onProgress?: (run: RunDetailDto) => void;
}

function sleepWithAbort(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Polling aborted', 'AbortError'));
      return;
    }
    const handle = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(handle);
      reject(new DOMException('Polling aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export async function fetchRunStatus(
  runId: string,
  options: { signal?: AbortSignal } = {},
): Promise<RunDetailDto> {
  return apiRequest<RunDetailDto>(`/api/runs/${encodeURIComponent(runId)}`, {
    method: 'GET',
    signal: options.signal,
  });
}

export async function pollRunUntilSettled(
  runId: string,
  options: PollRunOptions = {},
): Promise<RunDetailDto> {
  const { intervalMs = 500, maxAttempts = 60, signal, onProgress } = options;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    const run = await fetchRunStatus(runId, { signal });
    onProgress?.(run);

    if (run.status === 'succeeded') {
      return run;
    }
    if (run.status === 'failed' || run.status === 'cancelled') {
      throw new ApiError({
        message: run.error?.message ?? `Background run ${run.status}.`,
        status: run.error?.error_class === 'transient' ? 503 : 422,
        code: run.error?.code ?? 'RUN_FAILED',
        errorClass: run.error?.error_class ?? 'permanent',
        correlationId: run.id_correlation,
      });
    }

    if (attempt < maxAttempts - 1) {
      await sleepWithAbort(intervalMs, signal);
    }
  }

  throw new ApiError({
    message: `Timed out waiting for background run ${runId} to complete.`,
    status: 408,
    code: 'RUN_POLL_TIMEOUT',
    errorClass: 'transient',
    correlationId: '',
  });
}
