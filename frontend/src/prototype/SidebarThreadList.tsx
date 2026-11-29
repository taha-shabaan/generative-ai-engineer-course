// Left Sidebar: Chronological Per-User Thread History & Visitor Identity Footer

import { useMemo, useState } from 'react';
import {
  Check,
  Lock,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  Sparkles,
  Trash2,
  User,
  X,
} from 'lucide-react';
import { SPECIALIZED_AGENTS } from './mockData';
import type {
  AuthMode,
  ThreadRecord,
  VariantTheme,
} from './types';

interface SidebarThreadListProps {
  theme: VariantTheme;
  threads: ThreadRecord[];
  activeThreadId: string;
  authMode: AuthMode;
  freeRemaining: number;
  sandboxUnlocked: boolean;
  visitorId: string;
  oauthUserId: string;
  onSelectThread: (threadId: string) => void;
  onNewChat: () => void;
  onTogglePin: (threadId: string) => void;
  onRenameThread: (threadId: string, newTitle: string) => void;
  onDeleteThread: (threadId: string) => void;
  onSwitchAuthMode: () => void;
}

export function SidebarThreadList({
  theme,
  threads,
  activeThreadId,
  authMode,
  freeRemaining,
  sandboxUnlocked,
  visitorId,
  oauthUserId,
  onSelectThread,
  onNewChat,
  onTogglePin,
  onRenameThread,
  onDeleteThread,
  onSwitchAuthMode,
}: SidebarThreadListProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [editingThreadId, setEditingThreadId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState('');

  const visibleThreads = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return threads.filter((t) => {
      if (!q) return true;
      const agent = SPECIALIZED_AGENTS.find((a) => a.id === t.agentId);
      return (
        t.title.toLowerCase().includes(q) ||
        (agent?.name.toLowerCase().includes(q) ?? false) ||
        t.messages.some((m) => m.text.toLowerCase().includes(q))
      );
    });
  }, [threads, searchQuery]);

  const pinnedThreads = visibleThreads.filter((t) => t.isPinned);
  const todayThreads = visibleThreads.filter((t) => !t.isPinned && t.timeBucket === 'today');
  const previousThreads = visibleThreads.filter((t) => !t.isPinned && t.timeBucket === 'previous7Days');

  const commitRename = (threadId: string) => {
    const trimmed = draftTitle.trim();
    if (trimmed) {
      onRenameThread(threadId, trimmed);
    }
    setEditingThreadId(null);
    setDraftTitle('');
  };

  const renderThreadRow = (thread: ThreadRecord) => {
    const isActive = thread.id === activeThreadId;
    const agent = SPECIALIZED_AGENTS.find((a) => a.id === thread.agentId);
    const Icon = agent?.icon ?? Sparkles;
    const isLocked = agent?.access === 'gated' && authMode === 'public' && !sandboxUnlocked;
    const isEditing = editingThreadId === thread.id;

    return (
      <div
        key={thread.id}
        className={`group relative flex items-center gap-2 px-2 py-2 rounded-xl text-xs transition ${
          isActive ? theme.sidebarActiveItem : theme.sidebarIdleItem
        }`}
      >
        {isEditing ? (
          <div className="flex items-center gap-1 w-full">
            <input
              type="text"
              autoFocus
              value={draftTitle}
              onChange={(e) => setDraftTitle(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commitRename(thread.id);
                if (e.key === 'Escape') setEditingThreadId(null);
              }}
              className={`flex-1 min-w-0 rounded px-1.5 py-0.5 text-xs outline-none border ${
                theme.isDark
                  ? 'bg-black/40 border-white/20 text-white'
                  : 'bg-[#FAF9F6] border-[#1C1917] text-[#1C1917]'
              }`}
            />
            <button
              type="button"
              onClick={() => commitRename(thread.id)}
              className="p-1 rounded hover:bg-emerald-500/20 text-emerald-500 cursor-pointer"
              title="Save title"
            >
              <Check className="w-3 h-3" />
            </button>
          </div>
        ) : (
          <>
            <button
              type="button"
              onClick={() => onSelectThread(thread.id)}
              className="flex-1 min-w-0 flex items-center gap-2 text-left cursor-pointer"
            >
              <span
                className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 ${
                  isActive
                    ? theme.isDark
                      ? 'bg-white/15 text-white'
                      : 'bg-[#1C1917] text-[#FAF9F6]'
                    : theme.isDark
                    ? 'bg-white/6 text-neutral-300'
                    : 'bg-[#E7E5E4]/80 text-[#44403C]'
                }`}
                title={agent ? `${agent.number} · ${agent.name}` : 'General Hub'}
              >
                <Icon className="w-3.5 h-3.5" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1">
                  <span className="truncate font-medium leading-tight">{thread.title}</span>
                  {isLocked && <Lock className="w-2.5 h-2.5 text-amber-500 shrink-0" />}
                </div>
                <div className={`flex items-center gap-1.5 text-[10px] mt-0.5 ${theme.mutedText}`}>
                  <span className="truncate">{agent ? `${agent.number} ${agent.shortName}` : 'Hub'}</span>
                  <span>·</span>
                  <span>{thread.messages.length}t</span>
                  {thread.mergedFromVisitor && (
                    <span className="text-emerald-500 font-medium">· Merged</span>
                  )}
                </div>
              </div>
            </button>

            <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition shrink-0">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onTogglePin(thread.id);
                }}
                title={thread.isPinned ? 'Unpin thread' : 'Pin thread'}
                className={`p-1 rounded-md cursor-pointer ${
                  theme.isDark ? 'hover:bg-white/10 text-neutral-300' : 'hover:bg-[#E7E5E4] text-[#44403C]'
                }`}
              >
                {thread.isPinned ? <PinOff className="w-3 h-3" /> : <Pin className="w-3 h-3" />}
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditingThreadId(thread.id);
                  setDraftTitle(thread.title);
                }}
                title="Rename thread"
                className={`p-1 rounded-md cursor-pointer ${
                  theme.isDark ? 'hover:bg-white/10 text-neutral-300' : 'hover:bg-[#E7E5E4] text-[#44403C]'
                }`}
              >
                <Pencil className="w-3 h-3" />
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteThread(thread.id);
                }}
                title="Delete thread"
                className={`p-1 rounded-md cursor-pointer ${
                  theme.isDark ? 'hover:bg-rose-500/20 text-rose-300' : 'hover:bg-rose-100 text-rose-700'
                }`}
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          </>
        )}
      </div>
    );
  };

  const renderSection = (label: string, items: ThreadRecord[]) => {
    if (items.length === 0) return null;
    return (
      <div>
        <p className={`px-2 mb-1 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}>
          {label}
        </p>
        <div className="space-y-0.5">{items.map(renderThreadRow)}</div>
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full p-3">
      {/* Top Brand & New Chat */}
      <div className="flex items-center justify-between mb-2.5">
        <div className="flex items-center gap-2 px-1">
          <div className={`w-7 h-7 rounded-lg flex items-center justify-center ${theme.brandBadge}`}>
            <Sparkles className="w-4 h-4" />
          </div>
          <span className={`text-sm ${theme.headingFont}`}>9-Agent Hub</span>
        </div>
        <button
          type="button"
          onClick={onNewChat}
          title="Start new conversation thread"
          className={`px-2.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1 transition cursor-pointer ${theme.pillIdle}`}
        >
          <Plus className="w-3.5 h-3.5" /> New chat
        </button>
      </div>

      {/* Search History Input */}
      <div
        className={`mb-3 flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border ${
          theme.isDark ? 'bg-white/5 border-white/10' : 'bg-white border-[#E7E5E4]'
        }`}
      >
        <Search className={`w-3.5 h-3.5 shrink-0 ${theme.mutedText}`} />
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search threads..."
          className={`w-full bg-transparent text-xs focus:outline-none ${theme.inputText}`}
        />
        {searchQuery && (
          <button
            type="button"
            onClick={() => setSearchQuery('')}
            className="opacity-60 hover:opacity-100 cursor-pointer"
            aria-label="Clear thread search"
          >
            <X className="w-3 h-3" />
          </button>
        )}
      </div>

      {/* Chronological Thread Groups */}
      <div className="flex-1 overflow-y-auto space-y-3.5 pr-0.5">
        {visibleThreads.length === 0 ? (
          <div className={`px-2 py-6 text-center text-xs ${theme.mutedText}`}>
            No matching conversations. Click <span className="font-semibold">+ New chat</span> to start one.
          </div>
        ) : (
          <>
            {renderSection('Pinned', pinnedThreads)}
            {renderSection('Today', todayThreads)}
            {renderSection('Previous 7 Days', previousThreads)}
          </>
        )}
      </div>

      {/* Visitor Identity Footer */}
      <div className={`mt-2 pt-2.5 border-t ${theme.divider}`}>
        <button
          type="button"
          onClick={onSwitchAuthMode}
          title="Click to switch Visitor Identity (hub_visitor_id cookie ↔ Google OAuth automatic merge)"
          className={`w-full flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl text-left transition cursor-pointer ${theme.sidebarIdleItem}`}
        >
          <span className="flex items-center gap-2 min-w-0">
            <span
              className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 ${
                authMode === 'oauth'
                  ? 'bg-emerald-500/20 text-emerald-400'
                  : theme.isDark
                  ? 'bg-amber-500/20 text-amber-300'
                  : 'bg-amber-100 text-amber-800'
              }`}
            >
              <User className="w-3.5 h-3.5" />
            </span>
            <span className="min-w-0">
              <span className="block text-xs font-medium truncate">
                {authMode === 'oauth' ? 'Taha · Google OAuth' : 'Guest Sandbox'}
              </span>
              <span className={`block text-[10px] font-mono truncate ${theme.mutedText}`}>
                {authMode === 'oauth' ? oauthUserId : visitorId}
              </span>
            </span>
          </span>
          <span className={`text-[10px] shrink-0 font-medium text-right ${theme.mutedText}`}>
            {authMode === 'oauth' ? (
              'Unlimited'
            ) : (
              <>
                <span className="block">{freeRemaining}/15 turns</span>
                <span className="block text-[9px] opacity-75">{threads.length}/5 threads</span>
              </>
            )}
          </span>
        </button>
      </div>
    </div>
  );
}
