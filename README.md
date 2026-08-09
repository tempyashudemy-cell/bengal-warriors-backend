# Bengal Warriors Backend

Server-side Python API for the Bengal Warriors cricket tournament platform.

Built with **FastAPI** + **Supabase** (Python client).

---

## Prerequisites

- Python 3.12 or later
- pip

---

## 1. Create a virtual environment

```bash
python -m venv venv
```

---

## 2. Activate the virtual environment (Windows)

**PowerShell:**
```powershell
.\venv\Scripts\Activate.ps1
```

**Command Prompt:**
```cmd
venv\Scripts\activate.bat
```

You should see `(venv)` prefixed in your prompt.

---

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

## 4. Create your `.env` file

```bash
copy .env.example .env
```

Then open `.env` and fill in the required values (see section 5 below).

> **Important:** Never commit `.env` to source control. It is listed in `.gitignore`.

---

## 5. Required environment variables

| Variable | Description |
|---|---|
| `SUPABASE_URL` | Your Supabase project URL (e.g. `https://<ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Your Supabase **service-role** secret key — server-side only, never expose to the frontend |
| `CORS_ORIGINS` | Comma-separated list of allowed frontend origins (e.g. `http://localhost:3000,https://your-app.vercel.app`) |

Both `SUPABASE_URL` and `SUPABASE_SECRET_KEY` are found in your Supabase project dashboard under **Project Settings → API**.

The application will **fail at startup** with a clear error message if either required variable is missing or empty.

---

## 6. Start the development server

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.

Interactive API docs are at `http://localhost:8000/docs`.

---

## 7. Health endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Service identity — confirms the API process is running |
| `GET /health` | Basic liveness probe |
| `GET /health/supabase` | Supabase connectivity probe — returns `connected` or a `503` error (no credentials or data are exposed) |

### Example responses

**`GET /`**
```json
{"status": "ok", "service": "bengal-warriors-backend"}
```

**`GET /health`**
```json
{"status": "healthy"}
```

**`GET /health/supabase`**
```json
{"status": "healthy", "supabase": "connected"}
```

---

## Project structure

```
bengal-warriors-backend/
├── app/
│   ├── __init__.py       # Package marker
│   ├── main.py           # FastAPI app, CORS, routes
│   ├── config.py         # pydantic-settings configuration
│   └── supabase.py       # Reusable server-side Supabase client
├── .env                  # Local secrets — NOT committed
├── .env.example          # Variable names only — committed
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Security notes

- `SUPABASE_SECRET_KEY` is a **server-only** credential. It is never returned in API responses, never logged, and never used in frontend code.
- CORS is restricted to the origins listed in `CORS_ORIGINS`. Wildcard `*` is not used.
- `.env` and all `*.local` variants are excluded from Git via `.gitignore`.
