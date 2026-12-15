# 10-rag-system

RAG (Retrieval-Augmented Generation) system integrating vision-voice-multimodal capabilities with document retrieval. This branch merges vision-voice-multimodal changes into a comprehensive RAG system.

## Overview

This branch introduces a Retrieval-Augmented Generation system that combines:

- **Document retrieval** from various sources
- **Vision-voice-multimodal** capabilities from branch 09
- **RAG pipeline** for enhanced AI responses
- Context-aware document fetching and processing

## Project Structure

```
10-rag-system/
├── rag.py              # Core RAG pipeline implementation
├── My Documents/       # Sample documentation files
│   ├── Strawberry kingdom.txt
│   ├── Rabbit Company Sample.txt
│   └── Serena Company Sample.txt
├── .gitignore          # Git ignore configuration
├── README.md           # This file
```

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Run the RAG system
python 10-rag-system/rag.py
```

## Usage

The RAG system retrieves relevant documents and generates AI-powered responses based on the retrieved context.

## Commit History

- `e6e8c87a` - Merge 09-vision-voice-multimodal changes into 10-rag-system
- `9fb0d579` - Merge branch '09-rag-system' into 10-web-search-newsletter