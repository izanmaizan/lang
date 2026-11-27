import { Component, ElementRef, computed, effect, inject, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable, finalize, map } from 'rxjs';
import { AgentMode, HistoryItem, LangApiService, Message } from '../../services/lang-api';
import { ChatStore, MODES } from '../../services/chat-store';
import { ThemeService } from '../../services/theme';
import { MessageBubbleComponent } from '../message-bubble/message-bubble';

export interface PromptCard {
  text: string;
  icon: string;
  /** Warna ikon: primary, success, atau warning. */
  tone: 'primary' | 'success' | 'warning';
}

const SUGGESTIONS: Record<AgentMode, PromptCard[]> = {
  chat: [
    { text: 'Jelaskan RAG dengan analogi sederhana', icon: 'data_object', tone: 'primary' },
    { text: 'Beri 3 ide startup AI untuk UMKM', icon: 'rocket_launch', tone: 'success' },
    { text: 'Apa beda LangChain dan LangGraph?', icon: 'lightbulb', tone: 'warning' },
  ],
  tools: [
    { text: 'Hitung 15 pangkat 4 pakai Python', icon: 'calculate', tone: 'primary' },
    { text: 'Siapa penemu Python? Cari di Wikipedia', icon: 'menu_book', tone: 'success' },
    { text: 'Berita AI terbaru hari ini', icon: 'newspaper', tone: 'warning' },
  ],
  research: [
    { text: 'Perkembangan AI Agent di 2025', icon: 'trending_up', tone: 'primary' },
    { text: 'Tren LLM open source untuk Bahasa Indonesia', icon: 'translate', tone: 'success' },
  ],
};

const NEAR_BOTTOM_PX = 80;
let seq = 0;

const newMessage = (role: Message['role'], content: string, mode: AgentMode, loading = false): Message => ({
  id: `m${Date.now()}${++seq}`,
  role,
  content,
  mode,
  timestamp: new Date(),
  loading,
});

/** Riwayat maks 20 pesan terakhir, supaya payload tidak membengkak. */
const MAX_HISTORY = 20;
const toHistory = (m: Message): HistoryItem => ({ role: m.role, content: m.content });

@Component({
  selector: 'app-chat',
  standalone: true,
  host: { class: 'flex h-full min-w-0 flex-1 flex-col' },
  imports: [FormsModule, MessageBubbleComponent],
  templateUrl: './chat.html',
})
export class ChatComponent {
  private api = inject(LangApiService);
  readonly store = inject(ChatStore);
  readonly theme = inject(ThemeService);

  readonly modes = MODES;
  readonly currentMode = computed(() => MODES.find(m => m.value === this.store.mode()) ?? MODES[0]);
  readonly suggestions = computed(() => SUGGESTIONS[this.store.mode()]);
  readonly placeholder = computed(() =>
    this.store.mode() === 'research' ? 'Masukkan topik untuk diriset...' : 'Ketik pesan Anda di sini...'
  );
  /** Penjelasan singkat per mode, supaya beda ketiganya kelihatan. */
  readonly subtitle = computed(
    () =>
      ({
        chat: 'LLM langsung. Tanpa tools dan tanpa akses internet. Ingat riwayat percakapan.',
        tools: 'Agent dengan tools: cari internet, Wikipedia, Python REPL, dan baca file.',
        research: 'Riset multi-agent: rencana, pencarian, artikel, lalu review.',
      })[this.store.mode()]
  );
  readonly isEmpty = computed(() => this.store.messages().length === 0);

  readonly draft = signal('');
  readonly toast = signal<{ text: string; kind: 'error' | 'success' } | null>(null);
  /** true bila user berada dekat bawah; auto-scroll hanya saat true. */
  readonly stickToBottom = signal(true);

  private scroller = viewChild<ElementRef<HTMLElement>>('scroller');

  constructor() {
    // Auto-scroll hanya saat pesan berubah dan user memang di bawah.
    effect(() => {
      this.store.messages();
      if (!this.stickToBottom()) return;
      requestAnimationFrame(() => this.scrollToBottom());
    });
  }

  send(text: string = this.draft()) {
    const content = text.trim();
    if (!content || this.store.loading()) return;

    const mode = this.store.mode();
    const history = this.history();
    const pending = newMessage('assistant', '', mode, true);
    this.store.append(newMessage('user', content, mode));
    this.store.append(pending);
    this.draft.set('');
    this.stickToBottom.set(true);
    this.run(pending.id, content, mode, history);
  }

  /** Kirim ulang pertanyaan user yang mendahului respons assistant ini. */
  regenerate(assistantId: string) {
    if (this.store.loading()) return;
    const list = this.store.messages();
    const idx = list.findIndex(m => m.id === assistantId);
    const question = list.slice(0, idx).reverse().find(m => m.role === 'user');
    if (!question) return;
    // History = pesan sebelum pertanyaan asal, supaya tidak dobel.
    const history = list.slice(0, list.indexOf(question)).map(toHistory);
    this.store.patchMessage(assistantId, { content: '', loading: true, error: false, metadata: undefined });
    this.run(assistantId, question.content, question.mode, history);
  }

  async copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      this.showToast('Disalin ke clipboard', 'success');
    } catch {
      this.showToast('Gagal menyalin');
    }
  }

  onEnter(event: Event) {
    const key = event as KeyboardEvent;
    // Abaikan Enter saat IME (Jepang/Cina/Korea) sedang menyusun huruf.
    if (key.isComposing || key.shiftKey) return;
    key.preventDefault();
    this.send();
  }

  onScroll() {
    const el = this.scroller()?.nativeElement;
    if (!el) return;
    this.stickToBottom.set(el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX);
  }

  scrollToBottom() {
    const el = this.scroller()?.nativeElement;
    if (!el) return;
    // scrollTo tidak tersedia di jsdom; fallback ke scrollTop agar test tetap jalan.
    if (typeof el.scrollTo === 'function') el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    else el.scrollTop = el.scrollHeight;
    this.stickToBottom.set(true);
  }

  private run(id: string, content: string, mode: AgentMode, history: HistoryItem[] = []) {
    this.store.loading.set(true);
    const request$: Observable<{ content: string; metadata?: Record<string, string> }> =
      mode === 'chat' ? this.api.chat(content, history).pipe(map(r => ({ content: r.reply })))
      : mode === 'tools' ? this.api.tools(content, history).pipe(map(r => ({ content: r.reply })))
      : this.api.research(content).pipe(map(r => ({
          content: r.article,
          metadata: { Rencana: r.plan, 'Hasil riset': r.research },
        })));

    request$.pipe(finalize(() => this.store.loading.set(false))).subscribe({
      next: res => {
        // Model kadang balas kosong tanpa error. Jangan simpan bubble kosong.
        if (!res.content.trim()) {
          this.store.patchMessage(id, { content: 'Agent tidak mengembalikan jawaban. Coba ulangi.', loading: false, error: true });
          this.showToast('Balasan kosong dari agent');
          return;
        }
        this.store.patchMessage(id, { content: res.content, metadata: res.metadata, loading: false });
      },
      error: (err: Error) => {
        this.store.patchMessage(id, { content: err.message || 'Permintaan gagal', loading: false, error: true });
        this.showToast('Gagal menghubungi agent');
      },
    });
  }

  /** Pesan sebelumnya di percakapan aktif, tanpa bubble kosong/error/loading. */
  private history(): HistoryItem[] {
    return this.store
      .messages()
      .filter(m => m.content.trim() && !m.loading && !m.error)
      .map(toHistory)
      .slice(-MAX_HISTORY);
  }

  private showToast(text: string, kind: 'error' | 'success' = 'error') {    this.toast.set({ text, kind });
    setTimeout(() => this.toast.set(null), 3000);
  }
}
