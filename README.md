# Agentic Code Reviewer

AI-powered code review MVP. Submit source code and receive a structured review covering bugs, security, quality, suggestions, and an overall score.

## Backend

Python + FastAPI. The API calls Google Gemini and returns JSON.

### Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` in the project root and set `GEMINI_API_KEY`.

### Run

```bash
cd backend
uvicorn main:app --reload
```

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Review endpoint

`POST /review`

```json
{
  "language": "python",
  "code": "print('hello')"
}
```
