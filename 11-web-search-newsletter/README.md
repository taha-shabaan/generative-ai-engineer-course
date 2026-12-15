# 11-web-search-newsletter

Web search and newsletter generation using Tavily AI search. This branch adds web search capabilities and step-by-step Tavily agent implementation.

## Overview

This branch introduces web search and newsletter generation capabilities using Tavily's AI search API. Key features include:

- Step 1: Tavily search implementation (`step1_tavily_search.py`)
- Step 2: Tavily agent implementation (`step2_tavily_agent.py`)
- Web search workflow automation
- Newsletter generation from search results
- Configurable search parameters and result filtering

## Files

- `step1_tavily_search.py` - Initial Tavily search implementation
- `step2_tavily_agent.py` - Tavily agent for refined search and analysis
- `context_injection.py` - Context injection for search results
- `requirements.txt` - Dependencies list
- `.env.example` - Environment variable template
- README.md - This file

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Fill in your TAVILY_API_KEY
```

## Usage

```bash
# Step 1: Perform initial search
python 11-web-search-newsletter/step1_tavily_search.py

# Step 2: Refine with agent
python 11-web-search-newsletter/step2_tavily_agent.py
```

## Commit History

- `2e11228b` - upload current code
- `dd262d2e` - Merge branch '11-web-search-newsletter' into 12-coding-agent