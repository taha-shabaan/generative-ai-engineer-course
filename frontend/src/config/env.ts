export interface FrontendEnvConfig {
  apiBaseUrl: string;
  enableAudioTts: boolean;
  supabaseUrl: string;
}

function parseBooleanFlag(rawValue: string | undefined, defaultValue: boolean): boolean {
  if (rawValue === undefined || rawValue.trim() === '') {
    return defaultValue;
  }
  const normalized = rawValue.trim().toLowerCase();
  if (normalized === 'true' || normalized === '1' || normalized === 'yes') {
    return true;
  }
  if (normalized === 'false' || normalized === '0' || normalized === 'no') {
    return false;
  }
  throw new Error(`Invalid boolean environment flag value: "${rawValue}"`);
}

function normalizeApiBaseUrl(rawUrl: string | undefined): string {
  if (!rawUrl || rawUrl.trim() === '') {
    return '';
  }
  const trimmed = rawUrl.trim().replace(/\/+$/, '');
  if (trimmed.startsWith('/')) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      throw new Error(`Unsupported protocol "${parsed.protocol}"`);
    }
    return trimmed;
  } catch (err) {
    throw new Error(
      `Invalid VITE_API_BASE_URL "${rawUrl}": ${err instanceof Error ? err.message : String(err)}`,
    );
  }
}

export function loadEnvConfig(
  rawEnv: Record<string, string | undefined> = import.meta.env as Record<string, string | undefined>,
): FrontendEnvConfig {
  return {
    apiBaseUrl: normalizeApiBaseUrl(rawEnv.VITE_API_BASE_URL),
    enableAudioTts: parseBooleanFlag(rawEnv.VITE_ENABLE_AUDIO_TTS, true),
    supabaseUrl: normalizeApiBaseUrl(rawEnv.VITE_SUPABASE_URL),
  };
}

export const envConfig: FrontendEnvConfig = loadEnvConfig();
