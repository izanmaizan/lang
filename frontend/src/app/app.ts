import { Component, inject } from '@angular/core';
import { SidebarComponent } from './components/sidebar/sidebar';
import { ChatComponent } from './components/chat/chat';
import { ChatStore } from './services/chat-store';

@Component({
  selector: 'app-root',
  standalone: true,
  host: { class: 'block h-dvh' },
  imports: [SidebarComponent, ChatComponent],
  template: `
    <div class="drawer md:drawer-open h-full grid-rows-[minmax(0,1fr)] overflow-hidden bg-base-100 text-base-content">
      <input
        id="nav-drawer"
        type="checkbox"
        class="drawer-toggle"
        [checked]="store.navOpen()"
        (change)="store.navOpen.set($any($event.target).checked)"
      />
      <div class="drawer-content flex h-full min-w-0 flex-col">
        <app-chat />
      </div>
      <div class="drawer-side z-50 h-full">
        <label for="nav-drawer" class="drawer-overlay" aria-label="Tutup menu"></label>
        <app-sidebar />
      </div>
    </div>
  `,
})
export class App {
  readonly store = inject(ChatStore);
}
