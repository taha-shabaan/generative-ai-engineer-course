import { envConfig } from '../config/env';
import { mapBudgetSnapshotDto, type ApiErrorPayload } from '../types/api';
import type { BudgetSnapshot, ErrorClass } from '../types/domain';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly errorClass: ErrorClass;
  readonly correlationId: string;
  readonly suggestedFallbackModelId?: string;
  readonly retryAfterSeconds?: number;
  readonly breachedScope?: string;
  readonly budget?: BudgetSnapshot;

  constructor(params: {
    message: string;
    status: number;
    code: string;
    errorClass: ErrorClass;
    correlationId: string;
    suggestedFallbackModelId?: string;
    retryAfterSeconds?: number;
    breachedScope?: string;
    budget?: BudgetSnapshot;
  }) {
    super(params.message);
    this.name = 'ApiError';
    this.status = params.status;
    this.code = params.code;
    this.errorClass = params.errorClass;
    this.correlationId = params.correlationId;
    this.suggestedFallbackModelId = params.suggestedFallbackModelId;
    this.retryAfterSeconds = params.retryAfterSeconds;
    this.breachedScope = params.breachedScope;
    this.budget = params.budget;
  }
}

export function generateCorrelationId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `cor_${crypto.randomUUID()}`;
  }
  return `cor_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}

export function classifyHttpStatus(status: number): ErrorClass {
  if (status === 408 || status === 429 || status === 502 || status === 503 || status === 504) {
    return 'transient';
  }
  if (status >= 500) {
    return 'fatal';
  }
  return 'permanent';
}

export function buildApiUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${envConfig.apiBaseUrl}${normalizedPath}`;
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown;
  timeoutMs?: number;
  correlationId?: string;
}

export async function apiFetchRaw(path: string, options: RequestOptions = {}): Promise<Response> {
  const { body, timeoutMs = 15000, correlationId = generateCorrelationId(), headers, ...rest } = options;

  const controller = new AbortController();
  const timeoutHandle = setTimeout(() => controller.abort(), timeoutMs);

  const mergedHeaders = new Headers(headers);
  mergedHeaders.set('X-Correlation-ID', correlationId);

  let serializedBody: BodyInit | undefined;
  if (body instanceof FormData) {
    serializedBody = body;
  } else if (body !== undefined) {
    if (!mergedHeaders.has('Content-Type')) {
      mergedHeaders.set('Content-Type', 'application/json');
    }
    serializedBody = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(buildApiUrl(path), {
      ...rest,
      credentials: 'include',
      headers: mergedHeaders,
      body: serializedBody,
      signal: rest.signal ?? controller.signal,
    });
  } catch (err) {
    clearTimeout(timeoutHandle);
    const isAbort = err instanceof DOMException && err.name === 'AbortError';
    throw new ApiError({
      message: isAbort
        ? `Request timed out after ${timeoutMs}ms`
        : err instanceof Error
          ? err.message
          : 'Network request failed',
      status: isAbort ? 408 : 503,
      code: isAbort ? 'UPSTREAM_TIMEOUT' : 'NETWORK_ERROR',
      errorClass: 'transient',
      correlationId,
    });
  }

  clearTimeout(timeoutHandle);

  if (!response.ok) {
    let payload: Partial<ApiErrorPayload> = {};
    try {
      payload = (await response.json()) as Partial<ApiErrorPayload>;
    } catch {
      // Response body was not JSON; fall back to HTTP status classification.
    }

    throw new ApiError({
      message: payload.message ?? payload.detail ?? `Request failed with status ${response.status}`,
      status: response.status,
      code: payload.code ?? `HTTP_${response.status}`,
      errorClass: payload.error_class ?? classifyHttpStatus(response.status),
      correlationId: payload.id_correlation ?? correlationId,
      suggestedFallbackModelId: payload.suggested_fallback_model_id,
      retryAfterSeconds: payload.retry_after_seconds,
      breachedScope: payload.breached_scope,
      budget: payload.budget ? mapBudgetSnapshotDto(payload.budget) : undefined,
    });
  }

  return response;
}

export async function apiRequest<TResponse>(path: string, options: RequestOptions = {}): Promise<TResponse> {
  const correlationId = options.correlationId ?? generateCorrelationId();
  const response = await apiFetchRaw(path, { ...options, correlationId });
  if (response.status === 204) {
    return undefined as TResponse;
  }
  const contentType = (response.headers.get('content-type') ?? '').toLowerCase();
  if (contentType.includes('text/html')) {
    throw new ApiError({
      message: 'Backend API is not connected. Configure VITE_API_BASE_URL or connect the /api proxy.',
      status: 503,
      code: 'BACKEND_UNREACHABLE',
      errorClass: 'transient',
      correlationId,
    });
  }
  try {
    return (await response.json()) as TResponse;
  } catch {
    throw new ApiError({
      message: 'Backend API returned an invalid JSON response.',
      status: 502,
      code: 'INVALID_API_RESPONSE',
      errorClass: 'transient',
      correlationId,
    });
  }
}
