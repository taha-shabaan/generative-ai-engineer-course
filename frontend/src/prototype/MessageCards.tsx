// Message Cards — Rich inline cards rendered cleanly in both Dark Slate and Light Editorial themes

import {
  CloudSun,
  Mail,
  CheckCircle2,
  Table,
  Code2,
  PanelRight,
  Globe,
  FileText,
  Volume2,
} from 'lucide-react';
import type { ChatMessage, RightPanelTab, VariantTheme } from './types';
import { MockFoodPhotoThumb, MockGeneratedArtwork } from './MockVisuals';

interface MessageCardsProps {
  msg: ChatMessage;
  theme: VariantTheme;
  speakingMsgId: string | null;
  onToggleSpeak: (msgId: string) => void;
  onOpenPanel: (tab: RightPanelTab) => void;
}

export function MessageCards({
  msg,
  theme,
  speakingMsgId,
  onToggleSpeak,
  onOpenPanel,
}: MessageCardsProps) {
  if (!msg.meta) return null;

  return (
    <div className="mt-2.5 space-y-2.5">
      {msg.meta.attachedFood && (
        <div className={`flex items-center gap-2.5 p-2 rounded-xl ${theme.attachmentChip}`}>
          <MockFoodPhotoThumb />
          <div className="text-xs">
            <p className="font-medium">{msg.meta.attachedFood}</p>
            <p className="opacity-75 text-[11px]">Uploaded via /api/upload</p>
          </div>
        </div>
      )}

      {msg.meta.weatherCard && (
        <div className={`rounded-xl p-3.5 ${theme.cardSurface} flex flex-wrap items-center justify-between gap-3`}>
          <div className="flex items-center gap-3">
            <div className={`p-2.5 rounded-xl ${theme.isDark ? 'bg-sky-500/15 text-sky-400' : 'bg-sky-100 text-sky-700'}`}>
              <CloudSun className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold text-sm">{msg.meta.weatherCard.city}</span>
                <span className={`text-[11px] font-mono ${theme.mutedText}`}>{msg.meta.weatherCard.coords}</span>
              </div>
              <p className={`text-xs ${theme.mutedText}`}>
                {msg.meta.weatherCard.condition} · Humidity {msg.meta.weatherCard.humidity} · Wind {msg.meta.weatherCard.wind}
              </p>
            </div>
          </div>
          <div className="text-right">
            <div className="text-xl font-bold leading-none">{msg.meta.weatherCard.temp}</div>
            <div className={`text-[11px] mt-1 ${theme.mutedText}`}>{msg.meta.weatherCard.highLow}</div>
          </div>
        </div>
      )}

      {msg.meta.emailCard && (
        <div className={`rounded-xl p-3.5 ${theme.cardSurface} space-y-2`}>
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-semibold flex items-center gap-1.5">
              <Mail className="w-3.5 h-3.5 text-amber-500" />
              {msg.meta.emailCard.subject}
            </span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                theme.isDark ? 'bg-amber-500/15 text-amber-300' : 'bg-amber-100 text-amber-800'
              }`}
            >
              {msg.meta.emailCard.status}
            </span>
          </div>
          <p className={`text-[11px] font-mono ${theme.mutedText}`}>To: {msg.meta.emailCard.to}</p>
          <ul className="space-y-1 pt-1">
            {msg.meta.emailCard.highlights.map((h, idx) => (
              <li key={idx} className="text-xs flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                <span>{h}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {msg.meta.nutritionCard && (
        <div className={`rounded-xl p-3.5 ${theme.cardSurface} space-y-3`}>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <MockFoodPhotoThumb />
              <div>
                <p className="text-sm font-semibold">{msg.meta.nutritionCard.dish}</p>
                <span className={`text-[11px] ${theme.accentText}`}>{msg.meta.nutritionCard.confidence}</span>
              </div>
            </div>
            <div className="text-right">
              <span className="text-lg font-bold">{msg.meta.nutritionCard.calories}</span>
              <span className={`block text-[10px] uppercase tracking-wider ${theme.mutedText}`}>kcal</span>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            {[
              {
                label: 'Protein',
                val: msg.meta.nutritionCard.protein,
                color: theme.isDark ? 'text-emerald-400' : 'text-emerald-700',
              },
              {
                label: 'Carbs',
                val: msg.meta.nutritionCard.carbs,
                color: theme.isDark ? 'text-amber-400' : 'text-amber-700',
              },
              {
                label: 'Fats',
                val: msg.meta.nutritionCard.fat,
                color: theme.isDark ? 'text-sky-400' : 'text-sky-700',
              },
            ].map((m) => (
              <div
                key={m.label}
                className={`rounded-lg py-1.5 px-2 ${theme.isDark ? 'bg-white/5' : 'bg-[#F3F1EC]'}`}
              >
                <div className={`text-sm font-bold ${m.color}`}>{m.val}</div>
                <div className={`text-[10px] ${theme.mutedText}`}>{m.label}</div>
              </div>
            ))}
          </div>
          <p className={`text-xs ${theme.mutedText}`}>{msg.meta.nutritionCard.note}</p>
        </div>
      )}

      {msg.meta.imageCard && (
        <MockGeneratedArtwork
          title={msg.meta.imageCard.title}
          model={msg.meta.imageCard.model}
          ratio={msg.meta.imageCard.ratio}
          isDark={theme.isDark}
        />
      )}

      {msg.meta.panelHint && (
        <button
          type="button"
          onClick={() => onOpenPanel(msg.meta!.panelHint!)}
          className={`inline-flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-xl transition cursor-pointer ${theme.pillIdle}`}
        >
          {msg.meta.panelHint === 'sheets' ? (
            <Table className="w-3.5 h-3.5 text-emerald-500" />
          ) : (
            <Code2 className="w-3.5 h-3.5 text-cyan-500" />
          )}
          <span>
            {msg.meta.panelHint === 'sheets'
              ? 'Open Google Sheet in Workspace Panel'
              : 'Inspect Multi-Path Artifacts in Workspace Panel'}
          </span>
          <PanelRight className="w-3.5 h-3.5 opacity-70" />
        </button>
      )}

      {(msg.meta.webSources || msg.meta.ragSources || msg.meta.voiceReady) && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          {msg.meta.webSources?.map((src) => (
            <span
              key={src}
              className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full ${
                theme.isDark ? 'bg-sky-500/15 text-sky-300' : 'bg-sky-50 text-sky-700 border border-sky-200'
              }`}
            >
              <Globe className="w-2.5 h-2.5" /> {src}
            </span>
          ))}
          {msg.meta.ragSources?.map((doc) => (
            <button
              key={doc}
              type="button"
              onClick={() => onOpenPanel('rag')}
              className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full cursor-pointer ${
                theme.isDark
                  ? 'bg-emerald-500/15 text-emerald-300'
                  : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
              }`}
            >
              <FileText className="w-2.5 h-2.5" /> {doc}
            </button>
          ))}
          {msg.meta.voiceReady && (
            <button
              type="button"
              onClick={() => onToggleSpeak(msg.id)}
              className={`inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full cursor-pointer ${
                speakingMsgId === msg.id
                  ? 'bg-rose-500 text-white animate-pulse'
                  : theme.isDark
                  ? 'bg-violet-500/15 text-violet-300'
                  : 'bg-violet-50 text-violet-700 border border-violet-200'
              }`}
            >
              <Volume2 className="w-2.5 h-2.5" />
              {speakingMsgId === msg.id ? 'Playing Voice Reply...' : 'Play Spoken Reply'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
