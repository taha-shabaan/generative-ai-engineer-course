# Full-Stack AI Engineering Portfolio — LangChain, AI Agents, RAG & Web Apps

A collection of hands-on AI engineering projects demonstrating how to integrate LLMs, tool-calling agents, persistent memory, and Retrieval-Augmented Generation (RAG) into full-stack web applications and backend automations.

Built as a practical portfolio while completing the **Generative AI Engineer** curriculum on Udemy.

## Featured Full-Stack & AI Projects

| Project | Stack & Focus | Link |
|---|---|---|
| **Flask AI Chat App** | Full-stack Flask web app (`app.py`, `routes.py`, `agent.py`, HTML/CSS/JS) with chat history & user location context | [05-flask-chat-app](./05-flask-chat-app) |
| **Multimodal Vision & Voice Assistant** | Full-stack Django app (`config/`, `assistant/`) for image understanding/generation and voice interaction | [09-vision-voice-multimodal](./09-vision-voice-multimodal) |
| **Persistent Agent Memory (SQLite & PostgreSQL)** | Stateful agent conversations persisted in SQLite (`mainsqlite.py`) and PostgreSQL (`main-postgres.py`) | [04-agent-memory-sqlite-postgres](./04-agent-memory-sqlite-postgres) |
| **RAG Document Q&A System** | End-to-end Retrieval-Augmented Generation (`rag.py`) for document ingestion, embeddings, and retrieval | [10-rag-system](./10-rag-system) |
| **Local Coding Agent** | AI coding agent (`coding_agent.py`) that reads and interacts with local files | [12-coding-agent](./12-coding-agent) |

## Additional Agents & Automations

| # | Folder | Description |
|---|---|---|
| 01 | [01-setup](./01-setup) | Python environment setup & starter test |
| 02 | [02-ai-agent-langchain](./02-ai-agent-langchain) | Tool-calling AI agent in Python with LangChain |
| 03 | [03-build_weather_ai_agent](./03-build_weather_ai_agent) | Weather AI agent using LangGraph and OpenWeather integration |
| 08 | [08-google-sheets-automation](./08-google-sheets-automation) | Google Sheets automation + daily AI summaries via email |
| 11 | [11-web-search-newsletter](./11-web-search-newsletter) | Web search agent with Tavily (`step1_tavily_search.py`, `step2_tavily_agent.py`) for newsletter generation |

> **Note:** `06-local-free-llms` and `07-structured-output-pydantic` are currently placeholder folders awaiting code upload.

## Tech Stack

- **Backend & Web:** Python, Flask, Django
- **AI / Orchestration:** LangChain, LangGraph, Google Gemini (`langchain-google-genai`), Tavily (`langchain-tavily`)
- **Databases & Storage:** SQLite, PostgreSQL, Vector Embeddings (RAG)
- **Frontend:** HTML, CSS, JavaScript

## Quick Start

1. Clone the repository:
   ```bash
   git clone https://github.com/taha-shabaan/generative-ai-engineer-course.git
   cd generative-ai-engineer-course
   ```

2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Configure environment variables:
   ```bash
   cp .env.example .env
   # Add your GOOGLE_API_KEY and TAVILY_API_KEY
   ```

## Credential

- **Udemy Certificate:** Generative AI Engineer (LangChain, AI Agents & Projects) — *Certificate attached in LinkedIn profile*.
