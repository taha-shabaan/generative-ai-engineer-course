import { describe, expect, it } from 'vitest';
import { loadEnvConfig } from '../env';

describe('loadEnvConfig', () => {
  it('uses safe defaults when env vars are unset', () => {
    const config = loadEnvConfig({});
    expect(config.apiBaseUrl).toBe('');
    expect(config.enableAudioTts).toBe(true);
  });

  it('normalizes trailing slashes and parses boolean flags', () => {
    const config = loadEnvConfig({
      VITE_API_BASE_URL: 'http://127.0.0.1:8000/',
      VITE_ENABLE_AUDIO_TTS: 'false',
    });
    expect(config.apiBaseUrl).toBe('http://127.0.0.1:8000');
    expect(config.enableAudioTts).toBe(false);
  });

  it('strips surrounding quotes from URLs and boolean flags', () => {
    const config = loadEnvConfig({
      VITE_SUPABASE_URL: '"https://example.supabase.co/"',
      VITE_ENABLE_AUDIO_TTS: '"true"',
    });
    expect(config.supabaseUrl).toBe('https://example.supabase.co');
    expect(config.enableAudioTts).toBe(true);
  });

  it('throws on invalid URL or invalid boolean flag', () => {
    expect(() => loadEnvConfig({ VITE_API_BASE_URL: 'not-a-url' })).toThrow();
    expect(() => loadEnvConfig({ VITE_ENABLE_AUDIO_TTS: 'maybe' })).toThrow();
  });
});
