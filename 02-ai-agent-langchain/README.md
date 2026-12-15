# 02-ai-agent-langchain

LangChain AI agent with Google Gemini and dotenv configuration. This branch builds on the setup by creating a fully functional AI agent.

## Overview

This branch introduces a LangChain agent that uses Google's Gemini model with proper environment variable configuration. Key features include:

- Dotenv-based environment variable loading
- Gemini model initialization with proper parameters
- Agent creation and message invocation
- Interactive user prompt handling

## Files

- `main.py` - LangChain agent implementation
- `README.md` - This file

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Fill in your GOOGLE_API_KEY
```

## Usage

```bash
python 02-ai-agent-langchain/main.py
```

The agent will prompt for input and respond using the Google Gemini model.

## Commit History

- `6cfa9295` - 02-ai-agent-langchain: agent with Google Gemini and dotenv config