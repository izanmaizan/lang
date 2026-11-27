import { TestBed } from '@angular/core/testing';
import { ChatStore } from './chat-store';
import { Message } from './lang-api';

const msg = (id: string, role: Message['role'], content: string, loading = false): Message => ({
  id,
  role,
  content,
  mode: 'chat',
  timestamp: new Date(),
  loading,
});

describe('ChatStore', () => {
  let store: ChatStore;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({});
    store = TestBed.inject(ChatStore);
  });

  it('membuat percakapan baru saat pesan pertama masuk', () => {
    store.append(msg('a', 'user', 'Halo dunia'));
    expect(store.conversations().length).toBe(1);
    expect(store.conversations()[0].title).toBe('Halo dunia');
    expect(store.messages().length).toBe(1);
  });

  it('menambah pesan ke percakapan aktif, tidak membuat percakapan baru', () => {
    store.append(msg('a', 'user', 'satu'));
    store.append(msg('b', 'assistant', 'dua'));
    expect(store.conversations().length).toBe(1);
    expect(store.messages().map(m => m.id)).toEqual(['a', 'b']);
  });

  it('clear() memulai percakapan baru tanpa menghapus riwayat', () => {
    store.append(msg('a', 'user', 'satu'));
    store.clear();
    expect(store.messages().length).toBe(0);
    expect(store.conversations().length).toBe(1);
  });

  it('open() mengembalikan pesan dan mode percakapan lama', () => {
    store.append({ ...msg('a', 'user', 'tools'), mode: 'tools' });
    const id = store.conversations()[0].id;
    store.clear();
    store.open(id);
    expect(store.mode()).toBe('tools');
    expect(store.messages()[0].content).toBe('tools');
  });

  it('patchMessage() mengubah pesan di percakapan manapun', () => {
    store.append(msg('a', 'user', 'tanya'));
    store.append(msg('b', 'assistant', '', true));
    store.patchMessage('b', { content: 'jawab', loading: false });
    expect(store.messages()[1]).toMatchObject({ content: 'jawab', loading: false });
  });

  it('membuang pesan loading saat memuat ulang dari localStorage', () => {
    store.append(msg('a', 'user', 'tanya'));
    store.append(msg('b', 'assistant', '', true));
    // effect() jalan async; flush dulu supaya localStorage tertulis sebelum reset.
    TestBed.flushEffects();
    TestBed.resetTestingModule();
    TestBed.configureTestingModule({});
    const fresh = TestBed.inject(ChatStore);
    expect(fresh.conversations()[0].messages.map(m => m.id)).toEqual(['a']);
  });
});
