import { Component, inject, signal } from '@angular/core';
import { AgentMode, LangApiService } from '../../services/lang-api';
import { ChatStore, MODES } from '../../services/chat-store';

interface ToolLink {
  label: string;
  icon: string;
  href: string;
  /** Jika diisi, link membuka service di port tersebut pada host yang sama. */
  port?: number;
}

@Component({
  selector: 'app-sidebar',
  standalone: true,
  host: { class: 'block h-full' },
  templateUrl: './sidebar.html',
})
export class SidebarComponent {
  private api = inject(LangApiService);
  readonly store = inject(ChatStore);

  readonly modes = MODES;
  readonly online = signal<boolean | null>(null);
  readonly links: ToolLink[] = [
    { label: 'LangFlow', icon: 'account_tree', href: '', port: 7860 },
    { label: 'Langfuse', icon: 'monitoring', href: '', port: 3000 },
    { label: 'API Docs', icon: 'api', href: '/api/docs' },
  ];

  constructor() {
    this.api.health().subscribe({
      next: () => this.online.set(true),
      error: () => this.online.set(false),
    });
  }

  linkUrl(link: ToolLink): string {
    return link.port ? `${location.protocol}//${location.hostname}:${link.port}` : link.href;
  }

  go(mode: AgentMode) {
    this.store.setMode(mode);
    this.store.navOpen.set(false);
  }

  newChat() {
    this.store.clear();
    this.store.navOpen.set(false);
  }

  openConversation(id: string) {
    this.store.open(id);
  }

  removeConversation(event: Event, id: string) {
    event.stopPropagation();
    this.store.remove(id);
  }

  relativeTime(ts: number): string {
    const diff = Date.now() - ts;
    const min = Math.floor(diff / 60000);
    if (min < 1) return 'baru saja';
    if (min < 60) return `${min} menit lalu`;
    const hr = Math.floor(min / 60);
    if (hr < 24) return `${hr} jam lalu`;
    return `${Math.floor(hr / 24)} hari lalu`;
  }
}
