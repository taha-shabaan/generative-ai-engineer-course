import { Mic, X } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';

const WAVEFORM_BAR_HEIGHTS = [18, 30, 42, 24, 38, 46, 28, 34, 20, 40, 26, 16];

interface LiveVoiceCardProps {
  theme: HubThemeTokens;
  isListening: boolean;
  voiceAutoSpeak: boolean;
  samplePrompts: string[];
  onToggleListening: () => void;
  onToggleAutoSpeak: () => void;
  onSelectSample: (prompt: string) => void;
  onClose: () => void;
}

export function LiveVoiceCard({
  theme,
  isListening,
  voiceAutoSpeak,
  samplePrompts,
  onToggleListening,
  onToggleAutoSpeak,
  onSelectSample,
  onClose,
}: LiveVoiceCardProps) {
  return (
    <div
      role="dialog"
      aria-label="Live Voice"
      className={`absolute bottom-11 right-0 z-30 w-72 max-w-[calc(100vw-2rem)] rounded-2xl border p-3.5 shadow-2xl backdrop-blur-md ${
        theme.isDark
          ? 'border-white/15 bg-[#121622]/95 text-slate-100'
          : 'border-[#E7E5E4] bg-white/95 text-stone-900'
      }`}
    >
      <div className="mb-2.5 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              isListening ? 'animate-ping bg-rose-500' : 'bg-violet-500'
            }`}
          />
          <span className="text-xs font-semibold">
            {isListening ? 'Listening…' : 'AI Voice · Live Sample'}
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          className={`cursor-pointer rounded-lg p-1 ${theme.mutedText} hover:opacity-100`}
          aria-label="Close voice panel"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Animated Gemini-style Waveform */}
      <div
        data-testid="live-voice-waveform"
        className={`mb-3 flex h-12 items-center justify-center gap-1 rounded-xl px-3 ${
          theme.isDark ? 'bg-white/5' : 'bg-stone-100'
        }`}
      >
        {WAVEFORM_BAR_HEIGHTS.map((height, idx) => (
          <span
            key={idx}
            style={{
              height: `${isListening ? height : Math.max(10, Math.round(height * 0.45))}px`,
            }}
            className={`w-1 rounded-full transition-all duration-300 ${
              isListening
                ? 'animate-pulse bg-gradient-to-t from-violet-500 to-sky-400'
                : theme.isDark
                  ? 'bg-violet-400/50'
                  : 'bg-violet-500/60'
            }`}
          />
        ))}
      </div>

      {/* Quick Voice Samples */}
      <p
        className={`mb-1.5 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}
      >
        Sample Voice Prompts
      </p>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {samplePrompts.slice(0, 3).map((sample) => (
          <button
            key={sample}
            type="button"
            data-testid="live-voice-sample"
            onClick={() => onSelectSample(sample)}
            className={`max-w-full cursor-pointer truncate rounded-lg border px-2 py-1 text-left text-[11px] transition ${
              theme.isDark
                ? 'border-white/10 bg-white/5 text-slate-200 hover:bg-white/10'
                : 'border-stone-200 bg-stone-50 text-stone-700 hover:bg-stone-100'
            }`}
          >
            “{sample}”
          </button>
        ))}
      </div>

      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={onToggleListening}
          className={`flex h-8 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-full text-xs font-semibold transition ${
            isListening
              ? 'animate-pulse bg-rose-500 text-white'
              : 'bg-gradient-to-r from-violet-600 to-sky-500 text-white hover:opacity-95'
          }`}
        >
          <Mic className="h-3.5 w-3.5" />
          {isListening ? 'Stop Listening' : 'Start Listening'}
        </button>
        <button
          type="button"
          aria-pressed={voiceAutoSpeak}
          onClick={onToggleAutoSpeak}
          className={`h-8 cursor-pointer rounded-full border px-2.5 text-[11px] font-medium transition ${
            voiceAutoSpeak
              ? 'border-violet-500/40 bg-violet-600/20 text-violet-300'
              : theme.pillIdle
          }`}
        >
          {voiceAutoSpeak ? 'Auto-Speak ON' : 'Auto-Speak'}
        </button>
      </div>
    </div>
  );
}
