# AI Provider Configuration — Reroute AI

## 1. Supported Providers & Verified Models
- **Primary Provider:** Google Gemini (`google-genai==3.12.0`)
  - Default Model: `gemini-2.5-flash` (supported: `gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.0-flash`)
- **Fallback Provider:** Groq (`groq==1.7.0`)
  - Default Model: `openai/gpt-oss-120b` (supported: `openai/gpt-oss-120b`, `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`)

## 2. Environment Variables (`backend/.env.example`)
```ini
LLM_PROVIDER=gemini
LLM_FALLBACK_PROVIDER=groq
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
MAX_TOOL_ITERATIONS=8
LLM_TIMEOUT_SECONDS=20
LLM_MAX_RETRIES=2
ENABLE_LLM_FALLBACK=true
```
- **Security:** API keys are stored exclusively in `backend/.env` (gitignored), marked `repr=False` in `Settings`, and never exposed in API responses, logs, or reports.

## 3. Provider Availability States
Exposed safely via `GET /api/v1/ai/status` and `GET /api/v1/health`:
- `not_configured`: API key absent.
- `configured`: API key present; not yet called in this process.
- `connectivity_verified`: Last call succeeded.
- `rate_limited`: Last call hit 429 / quota limit.
- `unavailable`: Transient network, timeout, or 5xx error.
