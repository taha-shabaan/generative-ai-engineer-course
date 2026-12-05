import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../client';
import { pollRunUntilSettled } from '../runs';
import { uploadRagDocument } from '../uploads';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('202 Accepted async Run polling', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('uploads a PDF via 202 Accepted and polls /api/runs/<run_id> until succeeded', async () => {
    const progressStages: unknown[] = [];
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          {
            run_id: 'run_rag_1',
            id_correlation: 'cor_rag_1',
            status: 'queued',
            run_kind: 'rag_ingest',
            poll_url: '/api/runs/run_rag_1',
            document: {
              id: 'doc_1',
              name: 'q4.pdf',
              pages: 1,
              chunks: 0,
              size: '2 KB',
              status: 'indexing',
              s3_key: 'hub/rag/u1/doc_1_q4.pdf',
              s3_uri: 's3://bucket/hub/rag/u1/doc_1_q4.pdf',
              url: 'https://s3.example.com/q4.pdf?sig=1',
            },
          },
          202,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          run_id: 'run_rag_1',
          id_correlation: 'cor_rag_1',
          run_kind: 'rag_ingest',
          status: 'running',
          agent_id: 'general',
          model_id: '',
          thread_id: null,
          turn_id: null,
          input_tokens: 0,
          output_tokens: 0,
          total_tokens: 0,
          cost_usd: '0.000000',
          latency_ms: null,
          progress: { stage: 'chunking_and_indexing', percent: 55 },
          result: {},
          error: null,
          created_at: '2026-12-05T00:00:00Z',
          started_at: '2026-12-05T00:00:01Z',
          completed_at: null,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          run_id: 'run_rag_1',
          id_correlation: 'cor_rag_1',
          run_kind: 'rag_ingest',
          status: 'succeeded',
          agent_id: 'general',
          model_id: '',
          thread_id: null,
          turn_id: null,
          input_tokens: 0,
          output_tokens: 0,
          total_tokens: 0,
          cost_usd: '0.000000',
          latency_ms: 420,
          progress: { stage: 'completed', percent: 100 },
          result: {
            rag_document_id: 'doc_1',
            name: 'q4.pdf',
            pages: 5,
            chunks: 14,
            size: '2 KB',
            status: 'ready',
            s3_key: 'hub/rag/u1/doc_1_q4.pdf',
            s3_uri: 's3://bucket/hub/rag/u1/doc_1_q4.pdf',
            url: 'https://s3.example.com/q4.pdf?sig=2',
          },
          error: null,
          created_at: '2026-12-05T00:00:00Z',
          started_at: '2026-12-05T00:00:01Z',
          completed_at: '2026-12-05T00:00:02Z',
        }),
      );

    vi.stubGlobal('fetch', fetchMock);

    const file = new File(['%PDF-1.4'], 'q4.pdf', { type: 'application/pdf' });
    const doc = await uploadRagDocument(file, {
      intervalMs: 1,
      maxAttempts: 5,
      onProgress: (run) => progressStages.push(run.progress.stage),
    });

    expect(doc).toEqual({
      id: 'doc_1',
      name: 'q4.pdf',
      pages: 5,
      chunks: 14,
      size: '2 KB',
      status: 'ready',
      active: true,
      s3Key: 'hub/rag/u1/doc_1_q4.pdf',
      s3Uri: 's3://bucket/hub/rag/u1/doc_1_q4.pdf',
      url: 'https://s3.example.com/q4.pdf?sig=2',
    });
    expect(progressStages).toEqual(['chunking_and_indexing', 'completed']);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('throws classified ApiError when polled Run fails', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      jsonResponse({
        run_id: 'run_fail_1',
        id_correlation: 'cor_fail_1',
        run_kind: 'bulk_email',
        status: 'failed',
        agent_id: 'email',
        model_id: '',
        thread_id: null,
        turn_id: null,
        input_tokens: 0,
        output_tokens: 0,
        total_tokens: 0,
        cost_usd: '0.000000',
        latency_ms: 150,
        progress: { stage: 'delivering', percent: 25 },
        result: {},
        error: {
          code: 'BULK_EMAIL_DELIVERY_FAILED',
          message: 'Upstream SMTP timeout',
          error_class: 'transient',
        },
        created_at: '2026-12-05T00:00:00Z',
        started_at: '2026-12-05T00:00:01Z',
        completed_at: '2026-12-05T00:00:02Z',
      }),
    );

    vi.stubGlobal('fetch', fetchMock);

    await expect(
      pollRunUntilSettled('run_fail_1', { intervalMs: 1, maxAttempts: 3 }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      code: 'BULK_EMAIL_DELIVERY_FAILED',
      message: 'Upstream SMTP timeout',
      errorClass: 'transient',
      correlationId: 'cor_fail_1',
    } satisfies Partial<ApiError>);
  });
});
