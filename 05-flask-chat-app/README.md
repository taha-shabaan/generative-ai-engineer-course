# 05-flask-chat-app

Flask chat application with agent integration and session history. This branch wires the chat UI to the agent with session history support.

## Overview

This branch introduces a Flask-based chat application that integrates with the AI agent and manages session history. Key features include:

- Flask chat user interface
- Agent integration for message processing
- Session history tracking and management
- UI routes and template rendering

## Files

- `app.py` - Flask application setup
- `routes.py` - Chat routes and handler logic
- `agent.py` - AI agent integration
- `templates/chat.html` - Chat interface template
- `static/script.js` - Frontend JavaScript
- `README.md` - This file

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
flask run
# or
python app.py
```

## Usage

Navigate to `http://localhost:5000` in your browser to interact with the chat agent.

## Commit History

- `2bc931b6` - 05-flask-chat-app: wire chat UI to agent with session history