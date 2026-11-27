# Lang Stack — Agent Instructions

## Overview

**Lang** adalah stack AI lokal berbasis LangChain + LangGraph + LangFlow + Langfuse, berjalan di Docker Compose dan dapat diakses melalui satu port (`5000`). Frontend dibangun dengan Angular 22.

## Arsitektur

```
localhost:5000
├── /              → Angular 22 UI (container: lang-frontend)
├── /api/          → FastAPI + LangChain/LangGraph (container: lang)
├── /api/docs      → Swagger UI (spec di /openapi.json)
localhost:7860     → LangFlow visual builder (container: langflow), dibuka langsung di port
localhost:3000     → Langfuse tracing (container: langfuse-server), dibuka langsung di port
```

LangFlow dan Langfuse tidak lewat nginx subfolder karena asset-nya memakai path root-absolute (`/assets/...`) yang rusak di bawah `/flow/` dan `/monitor/`. Sidebar membangun URL dari `location.hostname` + port.

### Services (Docker Compose)

| Container | Image/Build | Port internal | Fungsi |
|-----------|-------------|---------------|--------|
| `lang-nginx` | `nginx:alpine` | 80→5000 | Reverse proxy satu pintu |
| `lang-frontend` | `./frontend` | 80 | Angular 22 UI |
| `lang` | `./` (FastAPI) | 8765 | Lang API (LangChain + LangGraph) |
| `langflow` | `langflowai/langflow:latest` | 7860 | Visual flow builder |
| `langfuse-server` | `ghcr.io/langfuse/langfuse:2` | 3000 | LLM tracing & monitoring |
| `langfuse-db` | `postgres:16-alpine` | 5432 | Database Langfuse |

## LLM Backend

Semua LLM request diarahkan ke **9router** (smart proxy lokal):
- **URL**: `http://host.docker.internal:20130/v1` (dari dalam Docker)
- **Model default**: `smart` (12-model fallback chain)
- **API Key**: ada di `.env` → `ROUTER_API_KEY`

## Struktur Direktori

```
lang/
├── app/
│   └── main.py          # FastAPI app — endpoint: /chat /tools /research /health
├── frontend/
│   ├── src/
│   │   ├── styles.css                      # SUMBER TOKEN: tema daisyUI light & dark + token --lang-*
│   │   └── app/
│   │       ├── app.ts                      # Shell: daisyUI drawer (sidebar = drawer-side)
│   │       ├── app.config.ts               # Angular providers
│   │       ├── services/
│   │       │   ├── lang-api.ts             # HTTP service ke /api/
│   │       │   ├── chat-store.ts           # State: mode, percakapan (localStorage), navOpen
│   │       │   ├── markdown.ts             # marked + highlight.js (satu instance)
│   │       │   └── theme.ts                # Toggle light/dark, simpan di localStorage
│   │       └── components/
│   │           ├── chat/                   # Header tab, welcome, composer, scroll
│   │           ├── sidebar/                # Brand, Chat Baru, Agent, Riwayat, Tools
│   │           └── message-bubble/         # Bubble user/assistant, aksi copy & regenerate
│   ├── Dockerfile                          # Multi-stage: node:22 build → nginx serve
│   └── nginx.conf                          # SPA routing + proxy /api/
├── nginx/nginx.conf                        # Nginx utama (routing ke semua service)
├── docker-compose.yml
├── Dockerfile                              # FastAPI image (python:3.12-slim)
├── requirements.txt                        # Python deps
└── .env                                    # ROUTER_API_KEY, ROUTER_BASE_URL, ROUTER_MODEL
```

## API Endpoints (`/api/`)

```
POST /api/chat      { message: string } → { reply, model }
POST /api/tools     { message: string } → { reply }          # DuckDuckGo, Wikipedia, Python REPL
POST /api/research  { topic: string }   → { topic, plan, research, article }  # 5-node LangGraph
GET  /api/health    → { status: "ok" }
```

## Cara Kerja Agent di `app/main.py`

- **`/chat`** — `ChatOpenAI` langsung, tidak ada tools
- **`/tools`** — `AgentExecutor` (langchain_classic) dengan tools: DuckDuckGoSearch, Wikipedia, PythonREPL, FileReader
- **`/research`** — `StateGraph` (LangGraph) 5 node: `planner → researcher → writer → reviewer → finalizer`

## Angular Frontend

- **Framework**: Angular 22, standalone components, Angular Signals
- **Styling**: Tailwind CSS v4 + daisyUI 5. Tema custom `light` (default) dan `dark` di `styles.css`. Jangan hardcode warna di template; pakai token.
- **Icon**: Material Icons (font di `index.html`), belum pakai Lucide
- **HTTP**: `LangApiService` di `services/lang-api.ts` — base URL `/api`
- **Rendering**: Markdown via `marked` + highlight.js (`services/markdown.ts`)
- **Riwayat**: disimpan di localStorage (`lang-conversations`, maks 30). Backend tidak punya riwayat.
- **Streaming**: tidak ada di backend. Jangan dibuat palsu.
- **3 Mode**: Chat / Tools Agent / Research (tiap mode punya endpoint berbeda)
- **Tidak ada auth**: tidak ada profil user, Settings, atau Sign Out. Jangan tambahkan tombol palsu.

## Perintah Penting

### Jalankan stack lengkap
```bash
cd ~/projects/lang
docker compose up -d
```

### Stop semua
```bash
docker compose down
```

### Rebuild setelah ubah kode Python (FastAPI)
```bash
docker compose build lang && docker compose up -d lang
```

### Rebuild setelah ubah kode Angular
```bash
cd frontend && npm run build && cd ..
docker compose build frontend && docker compose up -d frontend
```

### Dev mode Angular (lokal, bukan Docker)
```bash
cd frontend
npm start          # http://localhost:4200 — proxy /api/ ke localhost:5000
```

### Lihat log
```bash
docker compose logs -f lang          # FastAPI
docker compose logs -f lang-frontend # Nginx frontend
docker compose logs -f langflow
```

### Cek status
```bash
docker compose ps
curl http://localhost:5000/api/health
```

## Environment Variables (`.env`)

```
ROUTER_API_KEY=...            # API key 9router (jangan di-commit)
ROUTER_BASE_URL=http://host.docker.internal:20130/v1
ROUTER_MODEL=smart
```

Untuk Langfuse tracing, set di service `lang` di docker-compose:
```
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_SECRET_KEY=sk-...
LANGFUSE_HOST=http://langfuse-server:3000
```

## Dependensi Python Utama

```
fastapi, uvicorn          # API server
langchain==1.5.2          # LLM framework
langchain-openai          # OpenAI-compatible client (pakai 9router)
langchain-classic         # AgentExecutor (versi lama yang masih stabil)
langchain-community       # Tools: DuckDuckGo, Wikipedia
langchain-experimental    # PythonREPL
langgraph==1.2.24         # Multi-agent workflow (StateGraph)
duckduckgo-search, ddgs   # Search tool
wikipedia                 # Wikipedia tool
```

## Hal yang Perlu Diperhatikan

- **Port 9router**: Harus jalan di Mac host di port `20130` sebelum `lang` container bisa query LLM
- **`host.docker.internal`**: Digunakan container untuk akses Mac host — sudah dikonfigurasi di `extra_hosts`
- **Langfuse v2**: Pakai `:2` bukan `:3` karena v3 butuh ClickHouse
- **LangFlow login**: username `admin`, password `admin123`
- **Budget bundle Angular**: `maximumWarning` 650kB di `angular.json`. Naik dari 500kB karena highlight.js (`lib/common`)
- **Test frontend**: `cd frontend && npx ng test --watch=false` (Vitest + jsdom). `matchMedia` dan `Element.scrollTo` tidak tersedia di jsdom, jadi kode harus defensif
- **Healthcheck lang**: Pakai `python3 -c urllib.request` bukan `curl` karena `curl` tidak ada di image slim
