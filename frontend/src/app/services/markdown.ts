import { Marked } from 'marked';
import hljs from 'highlight.js/lib/common';

/** Satu instance marked untuk seluruh app. Code block di-highlight dengan highlight.js. */
const marked = new Marked({
  async: false,
  renderer: {
    code({ text, lang }) {
      const language = lang && hljs.getLanguage(lang) ? lang : undefined;
      const html = language
        ? hljs.highlight(text, { language }).value
        : hljs.highlightAuto(text).value;
      const label = (language ?? 'text').replace(/[^a-z0-9+#-]/gi, '');
      return `<pre><div class="mb-2 text-[11px] uppercase tracking-wide opacity-50">${label}</div><code class="hljs">${html}</code></pre>`;
    },
  },
});

export function renderMarkdown(text: string): string {
  return marked.parse(text) as string;
}
