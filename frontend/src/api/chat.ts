import { apiFetchRaw } from './client';
import type { ChatRequestDto, ChatSseEvent } from '../types/api';

export async function* streamChatTurn(
  payload: ChatRequestDto,
  options?: { signal?: AbortSignal },
): AsyncGenerator<ChatSseEvent> {
  const response = await apiFetchRaw('/api/chat', {
    method: 'POST',
    body: payload,
    timeoutMs: 60000,
    signal: options?.signal,
    headers: {
      Accept: 'text/event-stream',
    },
  });

  if (!response.body) {
    throw new Error('SSE stream missing response body');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split('\n\n');
    buffer = frames.pop() ?? '';

    for (const frame of frames) {
      const dataLines = frame
        .split('\n')
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trim());

      if (dataLines.length === 0) {
        continue;
      }

      const rawJson = dataLines.join('\n');
      if (rawJson === '[DONE]') {
        return;
      }

      yield JSON.parse(rawJson) as ChatSseEvent;
    }
  }
}
