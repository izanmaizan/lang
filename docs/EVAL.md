# EVAL — hasil golden set

Tanggal: 2026-11-27 22:25 · Mode: chat, tools, research
Hasil otomatis: **12/12** lolos

| Mode | ID | Hasil | Latensi | Prompt ver | Token in | Token out | Catatan |
|---|---|---|---|---|---|---|---|
| chat | chat-rag | PASS | 6841 ms | chat.system:v1 | 119 | 1019 | ok |
| chat | chat-langchain | PASS | 2567 ms | chat.system:v1 | 118 | 315 | ok |
| chat | chat-warna | PASS | 3109 ms | chat.system:v1 | 116 | 157 | ok |
| chat | chat-refusal | PASS | 2067 ms | chat.system:v1 | 127 | 146 | ok |
| tools | tools-python | PASS | 2567 ms | tools.system:v1 | 122 | - | ok |
| tools | tools-wiki | PASS | 5085 ms | tools.system:v1 | 121 | - | ok |
| tools | tools-aritmatika | PASS | 4070 ms | tools.system:v1 | 122 | - | ok |
| tools | tools-file-missing | PASS | 3565 ms | tools.system:v1 | 120 | - | ok |
| research | research-ai-agent | PASS | 45934 ms | research.planner:v1 | 0 | 7036 | ok |
| research | research-llm | PASS | 43667 ms | research.planner:v1 | 0 | 6871 | ok |
| research | research-docker | PASS | 45699 ms | research.planner:v1 | 0 | 7371 | ok |
| research | research-vector | PASS | 51206 ms | research.planner:v1 | 0 | 7982 | ok |

## Rubrik manual (isi 1–5)

| ID | Akurasi | Relevansi | Format | Rata-rata |
|---|---|---|---|---|
| chat-rag | | | | |
| chat-langchain | | | | |
| chat-warna | | | | |
| chat-refusal | | | | |
| tools-python | | | | |
| tools-wiki | | | | |
| tools-aritmatika | | | | |
| tools-file-missing | | | | |
| research-ai-agent | | | | |
| research-llm | | | | |
| research-docker | | | | |
| research-vector | | | | |

Ambang lulus: rata-rata ≥ 4 dan penolakan benar 100% (baris *refusal*).

Catatan: penilaian otomatis hanya memeriksa isi wajib dan panjang. Skor rubrik tetap manual.
