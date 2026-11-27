# PRD — RAG untuk Lang Stack

Status: draft · Versi 0.1 · Tanggal 2026-11-27

## 1. Ringkasan

Lang Stack sekarang punya tiga mode: Chat (LLM langsung), Tools Agent (search/Wikipedia/Python/file), dan Research (LangGraph 5 node). Tidak ada retrieval: model hanya menjawab dari pengetahuan internal dan hasil search.

PRD ini menambahkan mode keempat, **RAG**: jawaban disusun dari dokumen milik user, dengan sitasi ke sumbernya.

## 2. Kondisi saat ini (hasil analisa)

| Fakta | Bukti | Dampak |
|---|---|---|
| Tidak ada RAG | grep `embedding\|vectorstore\|retriever\|chroma\|faiss` = 0 hasil | Semua komponen RAG harus dibuat |
| 9router tidak punya endpoint embeddings | `POST /v1/embeddings` → `400 No credentials for provider: openai`; 1734 model di `/v1/models`, tidak ada yang `embed` | Embedding harus lokal atau retrieval leksikal |
| `numpy 2.5.5` sudah ada di image | `import numpy` di container `lang` | Bisa hitung cosine tanpa dependency baru |
| SQLite FTS5 tersedia | `create virtual table ... using fts5` OK di container | BM25 siap pakai tanpa dependency baru |
| `app/agents/*.py` (218 baris) tidak dipakai | `main.py` tidak meng-import-nya; logika diduplikasi inline | Perlu konsolidasi sebelum menambah modul |
| Frontend `AgentMode` = 3 nilai | `lang-api.ts:5`, `chat-store.ts:11-15` | Mode baru menyentuh 4 file |
| Tidak ada upload dokumen | tombol lampiran sudah dihapus karena tak ada endpoint | Endpoint ingest + UI upload harus dibuat |
| Riwayat hanya di localStorage | `chat-store.ts:25-27` | RAG harus stateless di server |

## 3. Tujuan

1. User bisa memasukkan dokumen (txt/md) dan bertanya tentang isinya.
2. Jawaban selalu menyertakan sitasi ke chunk sumber.
3. Model menolak menjawab bila jawaban tidak ada di dokumen ("tidak ada di dokumen"), tidak mengarang.
4. Instalasi tetap satu `docker compose up -d`, tanpa layanan baru (tanpa vector DB eksternal, tanpa API key tambahan).

## 4. Non-tujuan (fase 1)

- Reranking (cross-encoder), hybrid search, query expansion.
- PDF/DOCX/HTML ingestion.
- Multi-tenant, auth, izin per dokumen.
- Streaming jawaban (backend belum punya streaming; jangan dibuat palsu).
- Embedding neural (ditunda ke fase 2, lihat §12).

## 5. User & alur

**Persona:** satu user lokal (tanpa auth), sudah memakai mode Chat/Tools/Research.

**Alur utama**
1. User pilih mode **RAG**.
2. User unggah 1..N file (txt/md) atau memakai dokumen yang sudah ada di `RAG_DOCS_DIR`.
3. Sistem memecah dokumen jadi chunk, mengindeks, menampilkan jumlah chunk per file.
4. User bertanya.
5. Sistem mengambil 5 chunk teratas, menyusun jawaban, menampilkan panel **Sumber** berisi file + potongan teks + skor.
6. User bisa mengirim pertanyaan lanjutan; riwayat percakapan ikut dikirim (sama seperti mode Chat).

**Alur gagal**
- Dokumen kosong / tidak ada hasil retrieval → jawaban "Tidak ada di dokumen yang diunggah" + saran unggah dokumen.
- File > 10 MB atau ekstensi tidak didukung → 400 dengan pesan jelas, tidak ada data tersimpan.

## 6. Arsitektur

```
Angular (mode RAG)
   │  POST /api/rag/ingest (multipart)      POST /api/rag/query (JSON)
   ▼                                        ▼
FastAPI app/main.py ──────────────────────────────────────────┐
   │ app/rag/ingest.py   chunking + normalisasi              │
   │ app/rag/store.py    SQLite (FTS5 + tabel chunks)        │
   │ app/rag/retrieve.py BM25 top-k, opsional cosine         │
   │ app/rag/chain.py    prompt grounding + sitasi           │
   └── ChatOpenAI (9router /v1) ◄── konteks chunk + pertanyaan
```

**Penyimpanan:** satu file SQLite `RAG_DB_PATH=/data/rag.db` (volume `rag_data`). Tidak ada layanan baru.

**Skema**
```sql
CREATE TABLE docs (
  id INTEGER PRIMARY KEY, name TEXT, sha256 TEXT UNIQUE,
  size INTEGER, chunks INTEGER, created_at TEXT
);
CREATE TABLE chunks (
  id INTEGER PRIMARY KEY, doc_id INTEGER REFERENCES docs(id) ON DELETE CASCADE,
  idx INTEGER, text TEXT, embedding BLOB NULL
);
CREATE VIRTUAL TABLE chunks_fts USING fts5(text, content='chunks', content_rowid='id');
```
`sha256` mencegah dokumen sama diindeks dua kali.

## 7. Keputusan teknis

| Topik | Keputusan fase 1 | Alasan | Batas / upgrade |
|---|---|---|---|
| Model | Satu model untuk semua endpoint: `ROUTER_MODEL` dari `.env` (default `smart`). Tidak ada model/provider baru. | `smart` di 9router adalah combo dengan fallback chain, jadi tidak perlu key tambahan | Bisa diganti per request lewat field `model` (opsional) |
| Retrieval | BM25 via SQLite FTS5 | Nol dependency, native, cukup untuk pencarian kata kunci | Leksikal saja; upgrade ke embedding bila recall rendah |
| Embedding | Tidak dipakai (kolom `embedding` disiapkan) | 9router tidak menyediakan embeddings | Fase 2: `fastembed` (ONNX, ±90 MB, tanpa torch) |
| Chunking | 1000 karakter, overlap 150, pecah per paragraf lalu kalimat | Sederhana, deterministik, mudah diuji | Bisa naik ke token-based bila perlu |
| Bahasa | Normalisasi lowercase + buang tanda baca; FTS5 `unicode61` | Dokumen Indonesia | Stemming Indonesia tidak dipakai (tambah dependency) |
| Sitasi | Nomor `[1]`, `[2]` + panel Sumber | Verifikasi manual oleh user | — |
| Grounding | System prompt: jawab HANYA dari konteks, sebut "tidak ada di dokumen" bila kosong | Cegah halusinasi | — |
| Konteks | Maks 5 chunk, dipotong 4000 karakter total | Jaga biaya/limit model | — |
| Riwayat | 20 pesan terakhir dari frontend (pola sama dengan `/chat`) | Konsisten | — |

### 7.1 Model

Semua endpoint memakai `make_llm()` → `ChatOpenAI` ke 9router dengan `ROUTER_MODEL` (default `smart`). RAG tidak menambah model, provider, atau API key.

- `smart` = combo 9router dengan fallback chain 12 model. Kalau satu model gagal, 9router pindah otomatis.
- Override per request opsional lewat field `model` pada `/rag/query`; kosong berarti ikut `ROUTER_MODEL`.
- Embeddings tidak tersedia di 9router (§12), jadi RAG fase 1 tidak memanggil model embedding. Kalau fase 2 memakai embedding lokal, LLM tetap dari 9router.

## 8. API
```http
POST /api/rag/ingest        multipart/form-data: file=<binary>
201 { "doc": { "id": 3, "name": "kebijakan.md", "chunks": 42, "duplicate": false } }
400 { "detail": "Ekstensi tidak didukung. Pakai .txt atau .md" }

GET  /api/rag/docs
200 { "docs": [ { "id": 3, "name": "kebijakan.md", "chunks": 42, "created_at": "..." } ] }

DELETE /api/rag/docs/{id}
204

POST /api/rag/query
{ "question": "Berapa lama cuti?", "top_k": 5, "history": [ { "role": "user", "content": "..." } ] }
200 {
  "answer": "Cuti tahunan 12 hari [1].",
  "sources": [ { "n": 1, "doc": "kebijakan.md", "chunk": 7, "score": 3.21, "snippet": "Karyawan mendapat cuti 12 hari..." } ],
  "model": "smart"
}
```

Perubahan kontrak: hanya penambahan endpoint. `/chat`, `/tools`, `/research` tidak berubah.

## 9. UI

- Mode keempat di sidebar dan tab header: `RAG`, ikon `library_books`, deskripsi "Jawab dari dokumen yang diunggah, dengan sitasi".
- `AgentMode` jadi `'chat' | 'tools' | 'research' | 'rag'`.
- Panel **Dokumen** di mode RAG: daftar file, jumlah chunk, tombol hapus, tombol unggah (`<input type="file" accept=".txt,.md">`). Tombol unggah hanya tampil di mode RAG karena endpoint-nya nyata.
- Bubble jawaban RAG: panel collapse **Sumber** (pola sama dengan "Rencana"/"Hasil riset" di mode Research) berisi `[n] nama file · chunk · skor` + snippet.
- Placeholder composer: "Tanya tentang dokumen Anda...".
- Empty state: "Belum ada dokumen. Unggah .txt atau .md untuk mulai."
- Tanpa streaming, tanpa indikator progres palsu; status loading memakai pola yang sudah ada.

## 10. Kriteria penerimaan

1. Unggah `kebijakan.md` (50 KB) → respons 201, `chunks > 0`, muncul di daftar dokumen.
2. Unggah file yang sama dua kali → `duplicate: true`, tidak ada chunk baru.
3. Pertanyaan yang jawabannya ada di dokumen → jawaban memuat `[n]` dan `sources` tidak kosong; isi jawaban sesuai dokumen.
4. Pertanyaan di luar dokumen → jawaban menyatakan tidak ada di dokumen, `sources` kosong atau skor rendah.
5. File 11 MB → 400, tidak ada dokumen tersimpan.
6. Hapus dokumen → pertanyaan berikutnya tidak lagi menemukan chunk-nya.
7. `docker compose up -d` tanpa langkah manual; `curl /api/health` 200.
8. `ng build` dan `npx ng test --watch=false` lolos; tidak ada console error; tidak ada overflow horizontal di 375/768/1440 px.
9. Tidak ada dependency Python baru di fase 1 (kecuali `python-multipart` untuk upload FastAPI).

## 11. Milestone

| # | Isi | Output |
|---|---|---|
| M0 | Konsolidasi `app/agents/*.py` vs `main.py` jadi satu sumber | Tidak ada duplikasi logika |
| M1 | `app/rag/store.py` + `ingest.py` + CLI `python -m app.rag.ingest <dir>` | Indeks terbentuk, teruji tanpa HTTP |
| M2 | `/rag/ingest`, `/rag/docs`, `/rag/query` | Teruji dengan `curl` |
| M3 | Mode RAG di frontend + panel Dokumen + panel Sumber | Teruji di browser |
| M4 | Hardening: batas ukuran, sanitasi nama file, prompt injection guard | Kriteria §10 lolos |

## 12. Risiko & mitigasi

| Risiko | Dampak | Mitigasi |
|---|---|---|
| 9router tidak punya embeddings | Fase 2 butuh model lokal | Fase 1 leksikal; fase 2 `fastembed`, diuji dulu di luar container |
| Prompt injection dari isi dokumen | Model mengikuti instruksi di dokumen | Dokumen dibungkus penanda, system prompt melarang instruksi dari konteks; jangan pernah menjalankan tool dari isi dokumen |
| BM25 gagal pada sinonim ("cuti" vs "libur") | Recall rendah | Catat sebagai batas fase 1; fase 2 embedding |
| Dokumen besar membanjiri konteks | Biaya/limit | 5 chunk, potong 4000 karakter |
| `sha256` dobel antar file berbeda nama | Dokumen dianggap duplikat | Perilaku disengaja; tampilkan pesan |
| Nama file berbahaya (`../`) | Path traversal | Nama hanya disimpan sebagai metadata, file tidak ditulis ke disk |

## 13. Pertanyaan terbuka

1. Perlu PDF di fase 1? Menambah `pypdf`, parsing tabel buruk.
2. Perlu batas jumlah dokumen (mis. 200) atau ukuran total DB (mis. 200 MB)?
3. Perlu perintah hapus semua dokumen sekali klik?
4. Apakah dokumen ikut terhapus saat `docker compose down -v`? (default: ya, karena volume)
5. Perlu endpoint reindex semua dokumen setelah ganti strategi chunking?
