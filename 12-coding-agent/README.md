# 12-coding-agent

AI coding agent that interacts with files on your computer. This is the final branch that consolidates all previous functionality into a comprehensive coding agent capable of file manipulation and code operations.

## Overview

This is the culmination of all previous branches, integrating:

- **LangChain agent framework** with Google Gemini
- **Weather AI agent** with live data tools
- **Agent memory** with SQLite and Postgres checkpoint support
- **Flask chat application** with session history
- **Local LLM** configurations
- **Structured output** with Pydantic validation
- **Google Sheets automation** for data management
- **Multimodal assistant** with vision and voice
- **RAG system** for document retrieval
- **Web search and newsletter** generation
- **Tavily AI search** integration

## Project Structure

```
12-coding-agent/
├── agent_style.py      # Agent style and formatting configuration
├── coding_agent.py     # Main coding agent implementation
├── __pycache/          # Python cache directory
└── README.md           # This file
```

## Files

- `agent_style.py` - Agent style configuration and output formatting
- `coding_agent.py` - Main coding agent that can interact with files, read/write code, and perform computer-based tasks

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Fill in your GOOGLE_API_KEY and other required keys
```

## Usage

The coding agent can perform various file operations and code-related tasks through natural language commands. Refer to `coding_agent.py` for the full capability list.

## Commit History

- `dbbf4a61` - Upload coded changes
- `dd262d2e` - Merge branch '11-web-search-newsletter' into 12-coding-agent
- `2e11228b` - upload current code