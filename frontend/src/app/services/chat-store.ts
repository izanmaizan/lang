import { Injectable, computed, effect, signal } from '@angular/core';
import { AgentMode, Message } from './lang-api';

export interface ModeInfo {
  value: AgentMode;
  label: string;
  icon: string;
  description: string;
}

export const MODES: ModeInfo[] = [
  { value: 'chat', label: 'Chat', icon: 'chat', description: 'Chat langsung dengan Agent Smart' },
  { value: 'tools', label: 'Tools Agent', icon: 'build', description: 'Search internet, Python REPL, dan baca file' },
  { value: 'research', label: 'Research', icon: 'science', description: 'Multi-agent riset otomatis' },
];

export interface Conversation {
  id: string;
  title: string;
  mode: AgentMode;
  updatedAt: number;
  messages: Message[];
}

const KEY = 'lang-conversations';
const ACTIVE_KEY = 'lang-active-conversation';
const MAX_CONVERSATIONS = 30;
let seq = 0;

/** Percakapan disimpan di localStorage. Backend tidak menyediakan riwayat. */
@Injectable({ providedIn: 'root' })
export class ChatStore {
  readonly mode = signal<AgentMode>('chat');
  readonly loading = signal(false);
  /** Status drawer navigasi di mobile. */
  readonly navOpen = signal(false);
  /** Sidebar diciutkan jadi rail ikon. Hanya berefek di tablet (768–1279px). */
  readonly railCollapsed = signal(false);

  readonly conversations = signal<Conversation[]>(this.load());
  readonly activeId = signal<string | null>(this.loadActiveId());
  readonly active = computed(() => this.conversations().find(c => c.id === this.activeId()) ?? null);
  /** Pesan aktif. Dipakai ChatComponent. */
  readonly messages = computed(() => this.active()?.messages ?? []);

  constructor() {
    effect(() => {
      try {
        localStorage.setItem(KEY, JSON.stringify(this.conversations()));
        localStorage.setItem(ACTIVE_KEY, this.activeId() ?? '');
      } catch {
        // Quota penuh atau storage diblokir: riwayat tidak disimpan, chat tetap jalan.
      }
    });
  }

  setMode(mode: AgentMode) {
    this.mode.set(mode);
  }

  /** Mulai percakapan baru. Percakapan kosong tidak masuk riwayat sampai ada pesan. */
  clear() {
    this.activeId.set(null);
  }

  open(id: string) {
    const conv = this.conversations().find(c => c.id === id);
    if (!conv) return;
    this.activeId.set(id);
    this.mode.set(conv.mode);
    this.navOpen.set(false);
  }

  remove(id: string) {
    this.conversations.update(list => list.filter(c => c.id !== id));
    if (this.activeId() === id) this.activeId.set(null);
  }

  /** Tambah pesan ke percakapan aktif, atau buat percakapan baru jika belum ada. */
  append(message: Message) {
    const id = this.activeId();
    if (id && this.conversations().some(c => c.id === id)) {
      this.update(id, c => ({ ...c, messages: [...c.messages, message], updatedAt: Date.now() }));
      return;
    }
    const newId = `c${Date.now()}${++seq}`;
    const conv: Conversation = {
      id: newId,
      title: message.content.slice(0, 60) || 'Percakapan baru',
      mode: message.mode,
      updatedAt: Date.now(),
      messages: [message],
    };
    this.conversations.update(list => [conv, ...list].slice(0, MAX_CONVERSATIONS));
    this.activeId.set(newId);
  }

  /** Ganti satu pesan berdasarkan id, di percakapan mana pun. */
  patchMessage(messageId: string, changes: Partial<Message>) {
    this.conversations.update(list =>
      list.map(c =>
        c.messages.some(m => m.id === messageId)
          ? { ...c, messages: c.messages.map(m => (m.id === messageId ? { ...m, ...changes } : m)) }
          : c
      )
    );
  }

  private update(id: string, fn: (c: Conversation) => Conversation) {
    this.conversations.update(list => list.map(c => (c.id === id ? fn(c) : c)));
  }

  private loadActiveId(): string | null {
    const id = localStorage.getItem(ACTIVE_KEY);
    return id || null;
  }

  private load(): Conversation[] {
    try {
      const raw = JSON.parse(localStorage.getItem(KEY) ?? '[]') as Conversation[];
      // Timestamp kembali sebagai string dari JSON, ubah ke Date. Pesan loading tidak boleh tersisa.
      return raw.map(c => ({
        ...c,
        messages: c.messages
          .filter(m => !m.loading)
          .map(m => ({ ...m, timestamp: new Date(m.timestamp) })),
      }));
    } catch {
      return [];
    }
  }
}
