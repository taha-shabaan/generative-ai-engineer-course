import { apiRequest } from './client';
import type {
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

export async function uploadRagDocument(file: File): Promise<RagUploadResponseDto> {
  const formData = new FormData();
  formData.append('file', file);
  return apiRequest<RagUploadResponseDto>('/api/rag/upload', {
    method: 'POST',
    body: formData,
    timeoutMs: 45000,
  });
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
