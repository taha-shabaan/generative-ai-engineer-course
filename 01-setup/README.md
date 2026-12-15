# 01-setup

Initial LangChain setup script. This branch establishes the foundation for working with LangChain and Google Gemini AI models.

## Overview

This is the setup branch that configures the basic LangChain environment with Google's Gemini model. It includes:

- Initial chat model configuration using `init_chat_model`
- Environment variable setup via `.env`
- Basic model invocation and response printing

## Files

- `main.py` - Initial LangChain setup script
- `oops.txt` - Sample text file for model invocation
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
python 01-setup/main.py
```

## Commit History

- `955071b3` - 01-setup: first LangChain script