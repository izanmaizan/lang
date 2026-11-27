import { Component, computed, input, output, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Message } from '../../services/lang-api';
import { MODES } from '../../services/chat-store';
import { renderMarkdown } from '../../services/markdown';

@Component({
  selector: 'app-message-bubble',
  standalone: true,
  imports: [DatePipe],
  templateUrl: './message-bubble.html',
})
export class MessageBubbleComponent {
  message = input.required<Message>();

  /** Aksi yang di-handle parent (ChatComponent). */
  copy = output<string>();
  regenerate = output<void>();

  readonly copied = signal(false);
  readonly isUser = computed(() => this.message().role === 'user');
  readonly modeInfo = computed(() => MODES.find(m => m.value === this.message().mode));
  readonly html = computed(() => renderMarkdown(this.message().content));
  readonly meta = computed(() =>
    Object.entries(this.message().metadata ?? {}).map(([title, body]) => ({ title, html: renderMarkdown(body) }))
  );

  onCopy() {
    this.copy.emit(this.message().content);
    this.copied.set(true);
    setTimeout(() => this.copied.set(false), 1500);
  }
}
