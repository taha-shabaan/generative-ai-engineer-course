# 04-agent-memory-sqlite-postgres

Agent memory implementation with SQLite and Postgres checkpoint support. This branch splits SQLite and Postgres checkpoint implementations for agent memory management.

## Overview

This branch introduces agent memory checkpointing using both SQLite and Postgres databases. Key features include:

- SQLite checkpoint implementation for lightweight local memory
- Postgres checkpoint implementation for production-grade memory persistence
- Session history management
- Checkpoint checkpoint split into separate implementations

## Files

- `main-postgres.py` - Postgres checkpoint implementation
- `mainsqlite.py` - SQLite checkpoint implementation
- `data.db` - SQLite database file
- `README.md` - This file
- `.gitignore` - Git ignore configuration

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Database setup
# SQLite is configured automatically via data.db
# Postgres requires environment variable configuration
```

## Usage

Refer to the main checkpoint implementation files for usage examples.

## Commit History

- `05227295` - 04-agent-memory-sqlite-postgres: split SQLite and Postgres checkpoint implementations