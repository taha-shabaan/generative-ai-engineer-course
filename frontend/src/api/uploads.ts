import { apiRequest } from './client';
import { pollRunUntilSettled, type PollRunOptions } from './runs';
import type {
  RagUploadAcceptedDto,
  RagUploadResponseDto,
  UploadResponseDto,
  VoiceTranscribeResponseDto,
} from '../types/api';

export async function uploadAttachment(file: File): Promise<UploadResponseDto> {
  const formData = new FormData();
  formData.append('file', file);
  return apiRequest<UploadResponseDto>('/api/upload', {
    method: 'POST',
    body: formData,
    timeoutMs: 30000,
  });
}

export async function uploadRagDocument(
  file: File,
  pollOptions?: PollRunOptions,
): Promise<RagUploadResponseDto> {
  const formData = new FormData();
  formData.append('file', file);
  const payload = await apiRequest<RagUploadResponseDto | RagUploadAcceptedDto>('/api/rag/upload', {
    method: 'POST',
    body: formData,
    timeoutMs: 45000,
    signal: pollOptions?.signal,
  });

  if ('run_id' in payload) {
    const settled = await pollRunUntilSettled(payload.run_id, pollOptions);
    const result = settled.result;
    return {
      id: String(result.rag_document_id ?? payload.document.id),
      name: String(result.name ?? payload.document.name),
      pages: Number(result.pages ?? payload.document.pages),
      chunks: Number(result.chunks ?? payload.document.chunks),
      size: String(result.size ?? payload.document.size),
      status: (result.status as RagUploadResponseDto['status']) ?? 'ready',
      s3_key: typeof result.s3_key === 'string' ? result.s3_key : payload.document.s3_key,
      s3_uri: typeof result.s3_uri === 'string' ? result.s3_uri : payload.document.s3_uri,
      url: typeof result.url === 'string' ? result.url : payload.document.url,
    };
  }

  return payload;
}

export async function transcribeVoiceAudio(audioBlob: Blob): Promise<VoiceTranscribeResponseDto> {
  const formData = new FormData();
  formData.append('audio', audioBlob, 'voice-input.webm');
  return apiRequest<VoiceTranscribeResponseDto>('/api/voice/transcribe', {
    method: 'POST',
    body: formData,
    timeoutMs: 30000,
  });
}
