// Inline SVG Visuals & Live Component Preview (Theme-aware for Dark Slate & Light Editorial)

import { useState } from 'react';
import { Sparkles, CheckCircle2 } from 'lucide-react';
import type { VariantTheme } from './types';

export function MockFoodPhotoThumb() {
  return (
    <div className="relative w-24 h-16 rounded-xl overflow-hidden border border-black/10 shrink-0 shadow-sm">
      <svg viewBox="0 0 120 80" className="w-full h-full">
        <defs>
          <linearGradient id="bowlBg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#fef3c7" />
            <stop offset="100%" stopColor="#fed7aa" />
          </linearGradient>
        </defs>
        <rect width="120" height="80" fill="url(#bowlBg)" />
        <circle cx="60" cy="42" r="30" fill="#ffffff" stroke="#d6d3d1" strokeWidth="2.5" />
        <circle cx="60" cy="42" r="24" fill="#f5e6c8" />
        <ellipse cx="45" cy="37" rx="9" ry="6" fill="#65a30d" transform="rotate(-20 45 37)" />
        <ellipse cx="46" cy="37" rx="5" ry="3" fill="#bef264" transform="rotate(-20 46 37)" />
        <rect x="55" y="28" width="18" height="10" rx="4" fill="#b45309" transform="rotate(15 64 33)" />
        <rect x="57" y="38" width="16" height="9" rx="4" fill="#d97706" transform="rotate(-8 65 42)" />
        <circle cx="48" cy="52" r="5" fill="#ea580c" />
        <circle cx="58" cy="54" r="4.5" fill="#f97316" />
        <circle cx="68" cy="50" r="3" fill="#15803d" />
      </svg>
    </div>
  );
}

interface MockGeneratedArtworkProps {
  title: string;
  model: string;
  ratio: string;
  isDark: boolean;
}

export function MockGeneratedArtwork({ title, model, ratio, isDark }: MockGeneratedArtworkProps) {
  return (
    <div
      className={`mt-3 rounded-2xl overflow-hidden border shadow-md ${
        isDark ? 'border-white/10' : 'border-[#E7E5E4]'
      }`}
    >
      <div className="relative aspect-[16/9] w-full overflow-hidden">
        <svg viewBox="0 0 640 360" className="w-full h-full block">
          <defs>
            <linearGradient id="artSky" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0f172a" />
              <stop offset="48%" stopColor="#1e3a8a" />
              <stop offset="100%" stopColor="#0891b2" />
            </linearGradient>
            <radialGradient id="artGlow" cx="68%" cy="34%" r="48%">
              <stop offset="0%" stopColor="#67e8f9" stopOpacity="0.65" />
              <stop offset="50%" stopColor="#818cf8" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#0f172a" stopOpacity="0" />
            </radialGradient>
            <linearGradient id="cardGlass" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#ffffff" stopOpacity="0.06" />
            </linearGradient>
          </defs>
          <rect width="640" height="360" fill="url(#artSky)" />
          <rect width="640" height="360" fill="url(#artGlow)" />
          <ellipse cx="340" cy="190" rx="220" ry="72" fill="none" stroke="#38bdf8" strokeOpacity="0.28" strokeWidth="1.5" transform="rotate(-11 340 190)" />
          <ellipse cx="340" cy="190" rx="150" ry="48" fill="none" stroke="#c084fc" strokeOpacity="0.32" strokeWidth="1.5" transform="rotate(14 340 190)" />
          <rect x="108" y="84" width="180" height="114" rx="16" fill="url(#cardGlass)" stroke="#ffffff" strokeOpacity="0.28" />
          <rect x="128" y="106" width="84" height="10" rx="5" fill="#e0f2fe" fillOpacity="0.8" />
          <rect x="128" y="126" width="136" height="8" rx="4" fill="#bae6fd" fillOpacity="0.4" />
          <rect x="128" y="142" width="112" height="8" rx="4" fill="#bae6fd" fillOpacity="0.3" />
          <circle cx="258" cy="112" r="10" fill="#22d3ee" fillOpacity="0.85" />
          <rect x="330" y="128" width="204" height="126" rx="18" fill="url(#cardGlass)" stroke="#ffffff" strokeOpacity="0.35" />
          <rect x="352" y="152" width="110" height="10" rx="5" fill="#ffffff" fillOpacity="0.9" />
          <rect x="352" y="176" width="156" height="46" rx="10" fill="#0f172a" fillOpacity="0.4" />
          <circle cx="384" cy="199" r="9" fill="#34d399" />
          <circle cx="424" cy="199" r="9" fill="#fbbf24" />
          <circle cx="464" cy="199" r="9" fill="#a78bfa" />
          <circle cx="195" cy="245" r="7" fill="#38bdf8" />
          <circle cx="265" cy="272" r="5" fill="#f472b6" />
          <circle cx="495" cy="88" r="8" fill="#67e8f9" />
        </svg>
        <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-[11px] font-medium text-white/95 bg-slate-950/60 backdrop-blur-md px-3 py-1.5 rounded-xl border border-white/15">
          <span className="truncate">{title}</span>
          <span className="font-mono text-[10px] text-cyan-200 shrink-0 ml-2">
            {model} · {ratio}
          </span>
        </div>
      </div>
    </div>
  );
}

interface LiveComponentPreviewProps {
  theme: VariantTheme;
}

export function LiveComponentPreview({ theme }: LiveComponentPreviewProps) {
  const [annual, setAnnual] = useState(true);
  const price = annual ? 24 : 29;

  return (
    <div
      className={`rounded-xl border p-4 space-y-3 ${
        theme.isDark
          ? 'border-white/10 bg-[#212121] text-[#ECECEC]'
          : 'border-[#E7E5E4] bg-[#FAF9F6] text-[#1C1917]'
      }`}
    >
      <div className="flex items-center justify-between text-[10px] font-mono">
        <span className={`flex items-center gap-1.5 font-semibold ${theme.accentText}`}>
          <Sparkles className="w-3 h-3" /> SANDBOX LIVE PREVIEW
        </span>
        <span className={theme.mutedText}>React 19 + Tailwind v4</span>
      </div>

      <div
        className={`rounded-2xl border p-4 ${
          theme.isDark ? 'border-white/10 bg-[#171717]' : 'border-[#E7E5E4] bg-white shadow-xs'
        }`}
      >
        <div className="flex items-center justify-between">
          <span className={`text-[11px] font-semibold uppercase tracking-wider ${theme.accentText}`}>
            Pro Hub Tier
          </span>
          <button
            type="button"
            onClick={() => setAnnual((a) => !a)}
            className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium cursor-pointer transition ${theme.pillIdle}`}
          >
            {annual ? 'Annual (-20%)' : 'Monthly'}
          </button>
        </div>
        <div className="mt-3 flex items-baseline gap-1">
          <span className="text-3xl font-bold">${price}</span>
          <span className={`text-xs ${theme.mutedText}`}>/month</span>
        </div>
        <ul className="mt-3 space-y-1 text-[11px]">
          <li className="flex items-center gap-1.5">
            <CheckCircle2 className="w-3 h-3 text-emerald-500" /> All 9 Specialized Agents
          </li>
          <li className="flex items-center gap-1.5">
            <CheckCircle2 className="w-3 h-3 text-emerald-500" /> Pluggable LLM + Vector DB
          </li>
        </ul>
      </div>
    </div>
  );
}
