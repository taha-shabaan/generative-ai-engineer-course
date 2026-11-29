import type { ThemeMode } from '../types/domain';

export interface HubThemeTokens {
  mode: ThemeMode;
  isDark: boolean;
  rootBg: string;
  sidebarBg: string;
  headerBg: string;
  composerWrap: string;
  userBubble: string;
  botBubble: string;
  cardSurface: string;
  panelBg: string;
  pillActive: string;
  pillIdle: string;
  mutedText: string;
  headingFont: string;
  sendBtn: string;
  accentText: string;
  popoverBg: string;
  sidebarActiveItem: string;
  sidebarIdleItem: string;
  brandBadge: string;
  avatarBg: string;
  divider: string;
  inputText: string;
  gatingBanner: string;
  attachmentChip: string;
}

export function getHubTheme(mode: ThemeMode): HubThemeTokens {
  if (mode === 'dark') {
    return {
      mode: 'dark',
      isDark: true,
      rootBg: 'bg-[#212121] text-[#ECECEC] font-sans',
      sidebarBg: 'bg-[#171717] border-r border-white/10',
      headerBg: 'bg-[#212121]/90 backdrop-blur border-b border-white/10',
      composerWrap: 'bg-[#2F2F2F] border border-white/10 rounded-[26px] shadow-xl',
      userBubble: 'bg-[#2F2F2F] text-[#ECECEC] rounded-3xl px-4 py-3',
      botBubble: 'bg-transparent text-[#ECECEC] px-1 py-1',
      cardSurface: 'bg-[#2A2A2A] border border-white/10',
      panelBg: 'bg-[#171717] border-l border-white/10',
      pillActive: 'bg-white text-[#171717]',
      pillIdle: 'bg-white/5 text-neutral-300 hover:bg-white/10 border border-white/10',
      mutedText: 'text-neutral-400',
      headingFont: 'font-semibold tracking-tight',
      sendBtn: 'bg-white text-[#171717] hover:bg-neutral-200',
      accentText: 'text-emerald-400',
      popoverBg: 'bg-[#1F1F1F] border-white/15 text-neutral-100',
      sidebarActiveItem: 'bg-[#2F2F2F] text-white font-medium',
      sidebarIdleItem: 'text-neutral-300 hover:bg-white/5',
      brandBadge: 'bg-white text-[#171717]',
      avatarBg: 'bg-white/10 border border-white/15 text-emerald-400',
      divider: 'border-white/10',
      inputText: 'placeholder:text-neutral-500 text-white',
      gatingBanner: 'bg-amber-500/10 border-amber-500/30 text-amber-100',
      attachmentChip: 'bg-black/25 text-neutral-100',
    };
  }

  return {
    mode: 'light',
    isDark: false,
    rootBg: 'bg-[#FAF9F6] text-[#1C1917] font-sans',
    sidebarBg: 'bg-[#F3F1EC] border-r border-[#E7E5E4]',
    headerBg: 'bg-[#FAF9F6]/90 backdrop-blur border-b border-[#E7E5E4]',
    composerWrap:
      'bg-white border border-[#D6D3D1] rounded-[26px] shadow-[0_8px_28px_rgba(28,25,23,0.06)]',
    userBubble: 'bg-[#1C1917] text-[#FAF9F6] rounded-3xl px-4 py-3 shadow-sm',
    botBubble:
      'bg-white border border-[#E7E5E4] text-[#1C1917] rounded-2xl px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.03)]',
    cardSurface: 'bg-[#FAF9F6] border border-[#E7E5E4]',
    panelBg: 'bg-white border-l border-[#E7E5E4]',
    pillActive: 'bg-[#1C1917] text-white',
    pillIdle: 'bg-[#F5F5F4] text-[#44403C] hover:bg-[#E7E5E4] border border-[#E7E5E4]',
    mutedText: 'text-[#78716C]',
    headingFont: 'font-semibold tracking-tight',
    sendBtn: 'bg-[#1C1917] text-[#FAF9F6] hover:bg-[#292524]',
    accentText: 'text-emerald-700',
    popoverBg: 'bg-white border-[#E7E5E4] text-[#1C1917]',
    sidebarActiveItem: 'bg-white text-[#1C1917] font-semibold shadow-xs border border-[#E7E5E4]',
    sidebarIdleItem: 'text-[#44403C] hover:bg-[#E7E5E4]/60',
    brandBadge: 'bg-[#1C1917] text-[#FAF9F6]',
    avatarBg: 'bg-[#1C1917] text-[#FAF9F6] shadow-xs',
    divider: 'border-[#E7E5E4]',
    inputText: 'placeholder:text-[#78716C] text-[#1C1917]',
    gatingBanner: 'bg-amber-50/90 border-amber-200 text-amber-950',
    attachmentChip: 'bg-[#FAF9F6]/15 border border-white/15 text-[#FAF9F6]',
  };
}
