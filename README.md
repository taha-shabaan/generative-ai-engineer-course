# Full-Stack AI Engineering — LangChain, AI Agents, RAG & Web Apps

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LangChain](https://img.shields.io/badge/LangChain-AI_Agents-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://www.langchain.com/)
[![Flask](https://img.shields.io/badge/Flask-Full--Stack_Web-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Django](https://img.shields.io/badge/Django-Multimodal_App-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Agent_Memory-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Udemy Certified](https://img.shields.io/badge/Udemy-Verify_Certificate-A435F0?style=for-the-badge&logo=udemy&logoColor=white)](https://ude.my/UC-3413df97-17a8-4eb9-8875-dfb2310eef8f)

A hands-on portfolio of **Full-Stack & AI Engineering** projects built in Python—demonstrating how to ship LLMs, tool-calling agents, persistent SQLite/PostgreSQL memory, multimodal vision/voice workflows, and Retrieval-Augmented Generation (RAG) inside real web apps and backend automations.

## Live Portfolio Demos

### Combined Showcase (`05-flask-chat-app` + `09-vision-voice-multimodal` + `12-coding-agent`)

<p align="center">
  <img src="./asset/fullstack-ai-agents-demo.gif" alt="Full-Stack AI Agents Demo: Weather AI Agent, Multimodal Assistant & Sandboxed Coding Agent" width="720" />
</p>

<p align="center">
  <a href="./asset/fullstack-ai-agents-demo.mp4">Watch Combined HD Video (MP4)</a>
</p>

### Individual Project Demos

| Weather AI Agent (`05-flask-chat-app`) | Multimodal Assistant (`09-vision-voice-multimodal`) | Sandboxed Coding Agent (`12-coding-agent`) |
|---|---|---|
| <img src="./asset/weather-ai-agent-demo.gif" alt="Weather AI Agent Demo" width="260" /> | <img src="./asset/multimodal-assistant-demo.gif" alt="Multimodal Vision, Image Gen & Voice Demo" width="260" /> | <img src="./asset/coding-agent-demo.gif" alt="Sandboxed Coding Agent Demo" width="260" /> |
| [Watch Video (MP4)](./asset/weather-ai-agent-demo.mp4) • [Screenshot](./asset/flask-chat-demo.png) | [Watch Video (MP4)](./asset/multimodal-assistant-demo.mp4) • [App Code](./09-vision-voice-multimodal) | [Watch Video (MP4)](./asset/coding-agent-demo.mp4) • [App Code](./12-coding-agent/created_by_agent/app2) |

## Featured Full-Stack & AI Projects (`main` Branch)

| Project | Stack & Capabilities | Folder |
|---|---|---|
| **Flask AI Chat App** | Full-stack Flask web app (`app.py`, `routes.py`, `agent.py`, HTML/CSS/JS) with instant AJAX chat, animated thinking indicator, tool calling (weather & IP geolocation), and PostgreSQL-backed agent memory | [05-flask-chat-app](./05-flask-chat-app) |
| **Multimodal Vision & Voice Assistant** | Full-stack Django app (`config/`, `assistant/`) for image understanding/generation and voice communication | [09-vision-voice-multimodal](./09-vision-voice-multimodal) |
| **Persistent Agent Memory (SQLite & PostgreSQL)** | Stateful multi-turn agent memory persisted in SQLite (`mainsqlite.py`) and PostgreSQL (`main-postgres.py`) | [04-agent-memory-sqlite-postgres](./04-agent-memory-sqlite-postgres) |
| **RAG Document Q&A System** | End-to-end Retrieval-Augmented Generation (`rag.py`) for document ingestion, embeddings, and retrieval | [10-rag-system](./10-rag-system) |
| **Sandboxed App-Creator Coding Agent** | Modular CLI coding agent (`config.py`, `sandbox.py`, `tools.py`, `agent_style.py`, `coding_agent.py`) with isolated `created_by_agent/appN/` workspaces, surgical `edit_file`, `search_text`, confirmation-gated `run_command`, and 11/11 passing security unit tests | [12-coding-agent](./12-coding-agent) |

## Additional Agents & Automations

| # | Folder | Description |
|---|---|---|
| 01 | [01-setup](./01-setup) | Python environment setup & starter test |
| 02 | [02-ai-agent-langchain](./02-ai-agent-langchain) | Tool-calling AI agent in Python with LangChain |
| 03 | [03-build_weather_ai_agent](./03-build_weather_ai_agent) | Weather AI agent using LangGraph and OpenWeather integration |
| 08 | [08-google-sheets-automation](./08-google-sheets-automation) | Google Sheets automation + daily AI summaries via email |
| 11 | [11-web-search-newsletter](./11-web-search-newsletter) | Web search agent with Tavily (`step1_tavily_search.py`, `step2_tavily_agent.py`) for newsletter generation |

> **Note:** `06-local-free-llms` and `07-structured-output-pydantic` are placeholder folders currently awaiting code upload.

## Tech Stack

- **Backend & Web:** Python, Flask, Django
- **AI & Orchestration:** LangChain, LangGraph, Google Gemini (`langchain-google-genai`), Tavily (`langchain-tavily`)
- **Databases & Memory:** PostgreSQL (`PostgresSaver` / `psycopg3`), SQLite, Vector Embeddings (RAG)
- **Frontend:** HTML, CSS, Vanilla JavaScript (`fetch` API)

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
   # Add your GOOGLE_API_KEY, TAVILY_API_KEY (and SUPASE_DB_URL / OPENWEATHER_API_KEY for 05-flask-chat-app)
   ```

4. Run the Flask AI Chat App:
   ```bash
   cd 05-flask-chat-app
   python app.py
   ```

## Certification

Completed **Generative AI Engineer Bootcamp: Build AI Agents in Python** (Udemy, Dec 2026) — **Certificate ID:** `UC-3413df97-17a8-4eb9-8875-dfb2310eef8f`

[![Verify Udemy Certificate](https://img.shields.io/badge/Verify_Certificate_on_Udemy-A435F0?style=for-the-badge&logo=udemy&logoColor=white)](https://ude.my/UC-3413df97-17a8-4eb9-8875-dfb2310eef8f)

<p align="center">
  <a href="https://ude.my/UC-3413df97-17a8-4eb9-8875-dfb2310eef8f">
    <img src="./asset/udemy_certificate.jpg" alt="Udemy Generative AI Engineer Certificate - Taha Shabaan" width="680" />
  </a>
</p>
