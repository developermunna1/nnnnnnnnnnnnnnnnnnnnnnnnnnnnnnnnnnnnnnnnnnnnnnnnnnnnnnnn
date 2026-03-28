# HIT Checker

A web-based dashboard and tool suite for checking accounts, credit cards, and managing Telegram bots.

## Architecture

- **Backend**: Python 3.12 using the standard library `http.server` module
- **Frontend**: Pre-built React SPA (Vite build) served as static files
- **Authentication**: Telegram OTP-based login via bot API
- **API Proxy**: Proxies API requests to the live remote backend at `https://hitchkr.replit.app`

## Project Structure

```
hitchkr.replit.app (1)/
└── hitchkr.replit.app/
    ├── server.py         # Python HTTP server, API proxy, Telegram bot polling
    ├── autohitter.html   # React SPA entry point
    ├── favicon.png       # Site icon
    ├── api/              # Locally cached/scraped API response files (.html with JSON)
    │   ├── auth/
    │   ├── checker/
    │   ├── user/
    │   ├── tools/
    │   └── ...
    └── assets/           # Compiled Vite JS/CSS bundles
```

## Running Locally

The workflow "Start application" runs:
```
python3 'hitchkr.replit.app (1)/hitchkr.replit.app/server.py'
```

The server listens on port 5000 (0.0.0.0). Access the app at `/autohitter.html`.

## Key Configuration

- `PORT = 5000` in `server.py`
- `REMOTE_HOST = "https://hitchkr.replit.app"` — remote backend target
- `BOT_TOKEN` — Telegram bot token for OTP authentication (needs a valid token to function)

## Notes

- The Telegram bot polling runs as a daemon thread in the background
- In-memory session state means a VM deployment target is used (not autoscale)
- The server falls back to local `.html` files in the `api/` directory when the backend returns 401/403 on GET requests
