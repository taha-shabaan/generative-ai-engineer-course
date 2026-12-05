import { useState } from 'react';
import {
  Check,
  Lock,
  Pencil,
  Pin,
  PinOff,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { getAgentMeta } from '../../config/agents';
import type { HubThemeTokens } from '../../styles/themes';
import type { AuthMode, ThreadRecord } from '../../types/domain';

interface SidebarThreadListProps {
  theme: HubThemeTokens;
  threads: ThreadRecord[];
  activeThreadId: string | null;
  authMode: AuthMode;
  searchQuery: string;
  onSearchChange: (query: string) => void;
  onSelectThread: (threadId: string) => void;
  onTogglePin: (threadId: string) => void;
  onRenameThread: (threadId: string, newTitle: string) => void;
  onDeleteThread: (threadId: string) => void;
}

function isSameCalendarDay(isoDate: string, reference: Date): boolean {
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) {
    return false;
  }
  return (
    parsed.getFullYear() === reference.getFullYear() &&
    parsed.getMonth() === reference.getMonth() &&
    parsed.getDate() === reference.getDate()
  );
}

function isWithinLast7Days(isoDate: string, reference: Date): boolean {
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) {
    return false;
  }
  const sevenDaysAgoMs = reference.getTime() - 7 * 24 * 60 * 60 * 1000;
  return parsed.getTime() >= sevenDaysAgoMs;
}

export function SidebarThreadList({
  theme,
  threads,
  activeThreadId,
  authMode,
  searchQuery,
  onSearchChange,
  onSelectThread,
  onTogglePin,
  onRenameThread,
  onDeleteThread,
}: SidebarThreadListProps) {
  const [editingThreadId, setEditingThreadId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState('');

  const now = new Date();
  const pinnedThreads = threads.filter((thread) => thread.isPinned);
  const todayThreads = threads.filter(
    (thread) => !thread.isPinned && isSameCalendarDay(thread.updatedAt, now),
  );
  const previousThreads = threads.filter(
    (thread) =>
      !thread.isPinned &&
      !isSameCalendarDay(thread.updatedAt, now) &&
      isWithinLast7Days(thread.updatedAt, now),
  );
  const olderThreads = threads.filter(
    (thread) =>
      !thread.isPinned &&
      !isSameCalendarDay(thread.updatedAt, now) &&
      !isWithinLast7Days(thread.updatedAt, now),
  );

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
    const agent = getAgentMeta(thread.agentId);
    const Icon = agent.icon;
    const isLocked = agent.access === 'gated' && authMode === 'public';
    const isEditing = editingThreadId === thread.id;

    return (
      <div
        key={thread.id}
        data-testid={`thread-row-${thread.id}`}
        className={`group relative flex items-center gap-2 rounded-xl px-2 py-2 text-xs transition ${
          isActive ? theme.sidebarActiveItem : theme.sidebarIdleItem
        }`}
      >
        {isEditing ? (
          <div className="flex w-full items-center gap-1">
            <input
              type="text"
              aria-label="Edit thread title"
              autoFocus
              value={draftTitle}
              onChange={(e) => setDraftTitle(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commitRename(thread.id);
                if (e.key === 'Escape') {
                  setEditingThreadId(null);
                  setDraftTitle('');
                }
              }}
              className={`min-w-0 flex-1 rounded border px-1.5 py-0.5 text-xs outline-none ${
                theme.isDark
                  ? 'border-white/20 bg-black/40 text-white'
                  : 'border-[#1C1917] bg-[#FAF9F6] text-[#1C1917]'
              }`}
            />
            <button
              type="button"
              aria-label="Save thread title"
              onClick={() => commitRename(thread.id)}
              className="rounded p-1 text-emerald-500 hover:bg-emerald-500/20"
            >
              <Check className="h-3 w-3" />
            </button>
            <button
              type="button"
              aria-label="Cancel rename"
              onClick={() => {
                setEditingThreadId(null);
                setDraftTitle('');
              }}
              className={`rounded p-1 ${theme.mutedText}`}
            >
              <X className="h-3 w-3" />
            </button>
          </div>
        ) : (
          <>
            <button
              type="button"
              onClick={() => onSelectThread(thread.id)}
              className="flex min-w-0 flex-1 items-center gap-2 text-left"
            >
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-lg ${
                  isActive
                    ? theme.isDark
                      ? 'bg-white/15 text-white'
                      : 'bg-[#1C1917] text-[#FAF9F6]'
                    : theme.isDark
                      ? 'bg-white/5 text-neutral-300'
                      : 'bg-[#E7E5E4]/80 text-[#44403C]'
                }`}
                title={`${agent.number} · ${agent.name}`}
              >
                <Icon className="h-3.5 w-3.5" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1">
                  <span className="truncate font-medium leading-tight">{thread.title}</span>
                  {isLocked && <Lock className="h-2.5 w-2.5 shrink-0 text-amber-500" />}
                </div>
                <div className={`mt-0.5 flex items-center gap-1.5 text-[10px] ${theme.mutedText}`}>
                  <span className="truncate">
                    {agent.number} {agent.shortName}
                  </span>
                  <span>·</span>
                  <span>{Math.max(thread.turnCount, thread.messages.length)}t</span>
                  {thread.mergedFromVisitor && (
                    <span className="font-medium text-emerald-500">· Merged</span>
                  )}
                </div>
              </div>
            </button>

            <div className="flex shrink-0 items-center gap-0.5 opacity-0 transition focus-within:opacity-100 group-hover:opacity-100">
              <button
                type="button"
                aria-label={thread.isPinned ? 'Unpin thread' : 'Pin thread'}
                title={thread.isPinned ? 'Unpin thread' : 'Pin thread'}
                onClick={(e) => {
                  e.stopPropagation();
                  onTogglePin(thread.id);
                }}
                className={`rounded-md p-1 ${
                  theme.isDark ? 'text-neutral-300 hover:bg-white/10' : 'text-[#44403C] hover:bg-[#E7E5E4]'
                }`}
              >
                {thread.isPinned ? <PinOff className="h-3 w-3" /> : <Pin className="h-3 w-3" />}
              </button>
              <button
                type="button"
                aria-label="Rename thread"
                title="Rename thread"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditingThreadId(thread.id);
                  setDraftTitle(thread.title);
                }}
                className={`rounded-md p-1 ${
                  theme.isDark ? 'text-neutral-300 hover:bg-white/10' : 'text-[#44403C] hover:bg-[#E7E5E4]'
                }`}
              >
                <Pencil className="h-3 w-3" />
              </button>
              <button
                type="button"
                aria-label="Delete thread"
                title="Delete thread"
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteThread(thread.id);
                }}
                className={`rounded-md p-1 ${
                  theme.isDark ? 'text-rose-300 hover:bg-rose-500/20' : 'text-rose-700 hover:bg-rose-100'
                }`}
              >
                <Trash2 className="h-3 w-3" />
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
      <section aria-label={`${label} threads`} className="space-y-1">
        <p className={`px-2 text-[10px] font-semibold uppercase tracking-wider ${theme.mutedText}`}>
          {label}
        </p>
        <div className="space-y-0.5">{items.map(renderThreadRow)}</div>
      </section>
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col px-3 py-2">
      <div
        className={`mb-3 flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 ${
          theme.isDark ? 'border-white/10 bg-white/5' : 'border-[#E7E5E4] bg-white'
        }`}
      >
        <Search className={`h-3.5 w-3.5 shrink-0 ${theme.mutedText}`} />
        <input
          type="search"
          aria-label="Search threads"
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search threads..."
          className={`w-full bg-transparent text-xs outline-none ${theme.inputText}`}
        />
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto">
        {threads.length === 0 ? (
          <p className={`px-2 text-xs ${theme.mutedText}`}>
            {searchQuery.trim()
              ? 'No matching threads found.'
              : 'No threads yet. Start a conversation to create your first thread.'}
          </p>
        ) : (
          <>
            {renderSection('Pinned', pinnedThreads)}
            {renderSection('Today', todayThreads)}
            {renderSection('Previous 7 Days', previousThreads)}
            {renderSection('Older', olderThreads)}
          </>
        )}
      </div>
    </div>
  );
}
