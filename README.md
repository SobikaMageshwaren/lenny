# The Lenny Growth Assistant 🎙️

An elite AI companion and interactive Q&A assistant trained strictly on transcripts from **Lenny's Podcast**. It provides answers on product management, growth marketing, startup scaling, and leadership, utilizing a RAG (Retrieval-Augmented Generation) pipeline over the podcast's knowledge base.

---

## 🚀 Features

- **Transcripts RAG Engine**: Performs fast, local text searches across segment chunks of Lenny's Podcast transcripts using SQLite FTS5 (Full-Text Search).
- **Interactive Chat UI**: A high-fidelity, dark-themed responsive chat interface designed with modern CSS glassmorphism, responsive panels, and smooth transitions.
- **Dynamic LLM Engine Selector**: Allows switching between local engines (**Ollama**) and cloud APIs (**OpenAI, Gemini, Anthropic**). 
- **Ollama Auto-Discovery**: Automatically queries your local Ollama instance and defaults to the first available model (e.g. `phi3:latest`, `tinyllama:latest`) if the standard `llama3` is not found, avoiding setup friction.
- **Artifacts Preview Workspace**: A dedicated side-panel that renders generated HTML pages, interactive check-lists, SVG graphics, dashboard widgets, and Markdown files created by the LLM in real-time.
- **Conversation History**: Automatically stores previous chats and session titles in a local SQLite database (`lenny_chat.db`).

---

## 🛠️ Tech Stack

- **Backend**: Python, [FastAPI](https://fastapi.tiangolo.com/), SQLite (FTS5 + SQLAlchemy), Uvicorn.
- **Frontend**: Vanilla HTML5, CSS3, Javascript (ES6+), Google Fonts (Outfit, Inter, Fira Code), [Lucide Icons](https://lucide.dev/), [Markdown-IT](https://github.com/markdown-it/markdown-it), [PrismJS](https://prismjs.com/).
- **AI Engines**:
  - **Ollama** (Local running model support on `http://localhost:11434`)
  - **OpenAI** (`gpt-4o-mini`, etc.)
  - **Gemini** (`gemini-1.5-flash`, etc.)
  - **Anthropic** (`claude-3-5-sonnet`, etc.)

---

## 📥 Getting Started

### 1. Prerequisites
- **Python**: Version 3.10+
- **Ollama** (For running locally): Download and run Ollama from [ollama.com](https://ollama.com/). Make sure you pull at least one model (e.g. `ollama pull phi3:latest` or `ollama pull tinyllama`).

### 2. Installation

Clone this repository or navigate to your project directory, then install the Python dependencies:

```bash
pip install -r requirements.txt
```

### 3. Download & Ingest Podcast Transcripts

Run the ingestion script to download and extract transcripts from the source GitHub repository:

```bash
python ingest_transcripts.py
```

This will create a `data/transcripts/` directory containing the markdown transcripts of Lenny's Podcast episodes.

### 4. Initialize & Verify RAG Database

Initialize the database indexes and test the keyword retrieval search using:

```bash
python verify_rag.py
```

You should see a series of successful RAG searches returned directly in your console.

### 5. Running the Application

Start the FastAPI application server:

```bash
python run.py
```

You will see:
```text
Starting The Lenny Growth Assistant on http://127.0.0.1:8000
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

Open your browser and navigate to:
👉 **[http://localhost:8000](http://localhost:8000)**

---

## 📁 Project Structure

```text
├── backend/
│   ├── app.py           # FastAPI application & API endpoints
│   ├── database.py      # SQLAlchemy connection & DB Session config
│   ├── llm.py           # LLM Providers connector (Ollama, cloud endpoints)
│   ├── models.py        # SQL models for sessions & chat history
│   └── rag.py           # SQLite FTS5 index initialization and query search
├── data/
│   └── transcripts/     # Podcast episodes markdown (Generated after ingestion)
├── frontend/
│   ├── index.html       # Single-page client structure
│   ├── app.js           # Client actions, API fetching, Markdown parsing
│   └── style.css        # Premium Dark UX design styling
├── ingest_transcripts.py # Script to download and structure raw transcripts
├── run.py               # Starts uvicorn web server
└── verify_rag.py        # Validates database and RAG searches
```

---

## 🔑 Environment Setup (Optional)

If you plan to use cloud providers instead of Ollama, create a `.env` file in the root directory:

```env
OPENAI_API_KEY=your_openai_api_key
GEMINI_API_KEY=your_gemini_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key
```
