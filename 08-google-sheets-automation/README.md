# 08-google-sheets-automation

Google Sheets automation allow read, update, and append operations. This branch enables reading from and writing to Google Sheets files.

## Overview

This branch introduces Google Sheets automation capabilities, including:

- Read access to Google Sheets
- Update existing sheet data
- Append new rows to sheets
- Sheet file configuration and authentication

## Files

- `private-sheet.py` - Google Sheets private API access
- `email-dev-sender.py` - Email development sender configuration
- `items.txt` - Sample items data
- `requirements.txt` - Dependencies list
- README.md - This file

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Configure Google Sheets API
# 1. Create a Google Cloud project
# 2. Enable Google Sheets API
# 3. Set up OAuth 2.0 or API key authentication
```

## Usage

Refer to `private-sheet.py` for read/update/append operations on Google Sheets.

## Commit History

- `aeed01bf` - [ahead 3] allow to (read, update, append) to sheet file