# 🎬 Multimodal Video RAG Assistant

> Upload any video → ask questions about it in natural language.  
> Powered by Whisper STT, BLIP vision, FAISS vector search, and Ollama/OpenAI.

![Architecture](https://img.shields.io/badge/Stack-FastAPI%20%7C%20React%20%7C%20FAISS%20%7C%20Ollama-6366F1?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11-blue?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## What it does

| Feature | Description |
|---|---|
| 🗣️ Transcription | Whisper (faster-whisper) extracts speech with timestamps |
| 🖼️ Visual captioning | BLIP captions every frame — understands slides, diagrams, scenes |
| 🔍 Semantic search | FAISS + sentence-transformers finds relevant moments |
| 💬 RAG Q&A | Ask questions, get cited answers with timestamps |
| 📋 Summarization | Auto-generates structured video summaries |
| 🕐 Timeline search | Find every moment a topic was discussed |
| 🎙️ Speaker diarization | Optional — identifies who said what (pyannote.audio) |

---

## Architecture

```
Video File
    │
    ├─► [Audio Extractor] ──► WAV (mono 16kHz)
    │         │
    │         └─► [Whisper STT] ──► TranscriptSegments
    │                   │
    │                   └─► [Diarizer] (optional) ──► Speaker labels
    │                             │
    │                             └─► [Chunker] ──► TranscriptChunks
    │
    └─► [Frame Extractor] ──► JPEG frames every N seconds
              │
              └─► [BLIP Captioner] ──► VisualChunks

TranscriptChunks + VisualChunks
    │
    └─► [Embedder] (MiniLM-L6) ──► float32 vectors
              │
              └─► [FAISS Index] ──► persisted to disk

Query
    │
    └─► [Embedder] ──► [FAISS Search] ──► top-K chunks
                              │
                              └─► [Ollama/OpenAI] ──► Answer + Citations
```

---

## 🖥️ Running on your laptop

### Prerequisites

Install these before anything else:

**1. Docker Desktop**
- Download: https://www.docker.com/products/docker-desktop/
- After install, open Docker Desktop and let it start

**2. Ollama (local LLM — free, no API key needed)**
```bash
# macOS
brew install ollama

# Linux
curl -fsSL https://ollama.com/install.sh | sh

# Windows — download installer from https://ollama.com/download
```

Then pull the model (do this once, ~4GB download):
```bash
ollama pull llama3
ollama serve   # keep this running in a terminal
```

**3. Git**
```bash
# macOS
brew install git

# Ubuntu/Debian
sudo apt install git
```

---

### Step-by-step local setup

```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/multimodal-video-rag.git
cd multimodal-video-rag

# 2. Create your environment file
cp .env.example .env
# No edits needed for default local setup

# 3. Create data directories
mkdir -p data/uploads data/frames data/faiss

# 4. Build Docker images (first time: ~5-10 mins)
docker compose build

# 5. Start everything
docker compose -f docker-compose.dev.yml up

# 6. Run database migrations (in a new terminal)
docker compose exec backend alembic upgrade head

# 7. Open the app
open http://localhost:3000        # macOS
xdg-open http://localhost:3000    # Linux
# Windows: just open in browser
```

> ✅ You should see the VideoRAG UI. Upload an MP4 and start asking questions.

---

### Running without Docker (pure local dev)

If you don't want Docker, you can run each service manually.

**Requirements:**
- Python 3.11 (`pyenv install 3.11` or download from python.org)
- Node.js 20 (https://nodejs.org)
- PostgreSQL 16 (https://postgresql.org/download)
- Redis 7 (https://redis.io/download or `brew install redis`)
- FFmpeg (`brew install ffmpeg` / `sudo apt install ffmpeg`)

```bash
# ── Terminal 1: PostgreSQL
# Already installed and running (check with: pg_isready)
createdb videorag
createuser videorag --password   # set password: videorag_dev

# ── Terminal 2: Redis
redis-server

# ── Terminal 3: Ollama
ollama serve

# ── Terminal 4: Backend
cd backend
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Copy and edit the env file
cp .env.example .env
# Edit .env: set DATABASE_URL=postgresql+asyncpg://videorag:videorag_dev@localhost:5432/videorag

alembic upgrade head
uvicorn app.main:app --reload --port 8000

# ── Terminal 5: Celery worker
cd backend
source .venv/bin/activate
celery -A app.tasks.pipeline worker --loglevel=info

# ── Terminal 6: Frontend
cd frontend
npm install
npm run dev
# Opens at http://localhost:3000
```

---

### Environment variables explained

Edit `.env` to customize behavior:

| Variable | Default | What it does |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | Use `ollama` (local, free) or `openai` (needs API key) |
| `LLM_MODEL` | `llama3` | For Ollama: any model you've pulled. For OpenAI: `gpt-4o-mini` etc |
| `OPENAI_API_KEY` | _(empty)_ | Only needed if `LLM_PROVIDER=openai` |
| `WHISPER_MODEL` | `base` | Accuracy vs speed: `tiny` < `base` < `small` < `medium` < `large-v2` |
| `FRAME_INTERVAL_SECONDS` | `5` | Extract 1 frame every N seconds. Lower = more visual coverage, slower |
| `CHUNK_DURATION_SECONDS` | `60` | Size of each text chunk. 60s works well for most content |
| `MAX_UPLOAD_SIZE_MB` | `500` | Max video file size |
| `ENABLE_DIARIZATION` | `false` | Set `true` + add `HUGGINGFACE_TOKEN` to identify speakers |

---

### Troubleshooting common issues

**"Cannot connect to Ollama"**
```bash
# Make sure Ollama is running:
ollama serve
# And you've pulled the model:
ollama pull llama3
# Check it works:
curl http://localhost:11434/api/tags
```

**"Database connection refused"**
```bash
# Check postgres is healthy:
docker compose ps
# Or restart it:
docker compose restart postgres
# Run migrations if tables are missing:
docker compose exec backend alembic upgrade head
```

**"Processing stuck at 0%"**
```bash
# Check the Celery worker is running:
docker compose logs worker
# Restart it:
docker compose restart worker
```

**Video plays but no answers returned**
```bash
# Check FAISS index has vectors:
curl http://localhost:8000/health
# Should show "total_vectors" > 0 for your video
```

**Out of memory during captioning (BLIP)**
```bash
# Reduce frame extraction frequency:
# In .env: FRAME_INTERVAL_SECONDS=30
# Or reduce batch size in captioner.py: batch_size=2
```

---

## 📡 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check + FAISS stats |
| `POST` | `/api/videos/upload` | Upload video file |
| `GET` | `/api/videos/` | List all videos |
| `GET` | `/api/videos/{id}` | Video detail with chunk counts |
| `GET` | `/api/videos/{id}/status` | Processing status + progress % |
| `DELETE` | `/api/videos/{id}` | Delete video and all data |
| `POST` | `/api/videos/{id}/reprocess` | Re-run failed processing |
| `POST` | `/api/videos/{id}/query` | Ask a question |
| `POST` | `/api/videos/{id}/summarize` | Generate summary |
| `POST` | `/api/videos/{id}/timeline-search` | Find topic mentions |

**Full interactive docs:** http://localhost:8000/docs

---

## 🚀 Uploading to GitHub

### First time setup

```bash
# 1. Create a new repo on GitHub
# Go to https://github.com/new
# Name it: multimodal-video-rag
# Set to Public or Private
# Do NOT initialize with README (we already have one)
# Click "Create repository"

# 2. Initialize git in your project
cd multimodal-video-rag
git init
git add .
git commit -m "feat: initial multimodal video RAG implementation"

# 3. Connect to GitHub and push
git remote add origin https://github.com/YOUR_USERNAME/multimodal-video-rag.git
git branch -M main
git push -u origin main
```

### .gitignore (create this file)

```bash
cat > .gitignore << 'EOF'
# Python
__pycache__/
*.py[cod]
*.pyo
.venv/
venv/
*.egg-info/
dist/
.pytest_cache/
.coverage
htmlcov/

# Node
node_modules/
dist/
.vite/

# Data (don't commit uploads/frames/model files)
data/
*.wav
*.faiss
*.pkl
backend/faiss_index/

# Environment
.env
*.env.local

# IDE
.vscode/
.idea/
*.swp
.DS_Store

# Docker volumes
pgdata/

# Model caches
.cache/
models/
EOF
```

### Workflow for future changes

```bash
# After making changes:
git add .
git commit -m "feat: describe what you changed"
git push
```

### Recommended GitHub repo description

```
Multimodal Video RAG — ask questions about any video using AI.
Whisper STT + BLIP vision + FAISS + Ollama/OpenAI. FastAPI + React.
```

**Topics to add:** `rag`, `llm`, `fastapi`, `react`, `whisper`, `faiss`, `ollama`, `computer-vision`, `nlp`

---

## ⚡ Performance tips

| Situation | Fix |
|---|---|
| Transcription too slow | Use `WHISPER_MODEL=tiny` for speed, `medium` for accuracy |
| Too many frames (slow captioning) | Increase `FRAME_INTERVAL_SECONDS=30` or `60` |
| LLM responses too slow | Switch to OpenAI: `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-4o-mini` |
| Running out of disk | Set `MAX_UPLOAD_SIZE_MB=200`, delete old videos via UI |
| Want better visual understanding | Swap BLIP for LLaVA (requires code change in `captioner.py`) |

**Expected processing times on a typical laptop (CPU-only):**
- 5-min video: ~2-3 minutes
- 30-min video: ~10-15 minutes  
- 1-hour video: ~25-35 minutes

---

## Project structure

```
multimodal-video-rag/
├── backend/
│   ├── app/
│   │   ├── config.py           # All settings via pydantic-settings
│   │   ├── database.py         # Async SQLAlchemy engine
│   │   ├── main.py             # FastAPI app, routers, middleware
│   │   ├── models/             # SQLAlchemy ORM (VideoFile, Chunk, ChatSession)
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   ├── routers/            # upload, status, process, query
│   │   ├── services/
│   │   │   ├── audio_extractor.py   # FFmpeg audio extraction
│   │   │   ├── transcriber.py       # faster-whisper STT
│   │   │   ├── chunker.py           # Time-window chunking
│   │   │   ├── frame_extractor.py   # FFmpeg frame extraction
│   │   │   ├── captioner.py         # BLIP image captioning
│   │   │   ├── embedder.py          # sentence-transformers
│   │   │   ├── vector_store.py      # FAISS index management
│   │   │   ├── retriever.py         # Hybrid semantic+keyword retrieval
│   │   │   ├── llm_client.py        # Ollama + OpenAI client
│   │   │   ├── rag_engine.py        # RAG orchestration + summarization
│   │   │   ├── summarizer.py        # Summarization wrapper
│   │   │   └── diarizer.py          # Speaker diarization (pyannote)
│   │   ├── tasks/
│   │   │   └── pipeline.py          # Celery 8-stage pipeline
│   │   └── utils/
│   │       ├── time_utils.py        # Timestamp formatting
│   │       └── file_utils.py        # Path helpers
│   ├── alembic/                # DB migrations
│   ├── tests/                  # pytest test suite
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.jsx             # 3-panel layout
│       ├── components/         # VideoUploader, ChatInterface, SummaryPanel, etc.
│       ├── hooks/              # useVideoUpload, useChat, useProcessingStatus
│       └── services/api.js     # Axios API client
├── docker-compose.yml
├── docker-compose.dev.yml
├── Makefile
└── .env.example
```

---

## License

MIT — use freely, credit appreciated.
