AI-Powered Drug Information Chatbot

Overview
- FastAPI backend with JWT auth
- Server-side PDF ingestion of official drug labels (data/pdfs)
- TF-IDF retrieval over ingested pages
- GenAI generation with page citations (uses OpenAI if OPENAI_API_KEY set; otherwise deterministic fallback)
- Simple static frontend (login/signup + chat)

Quickstart
1) Python 3.11+ and pip
2) pip install -r requirements.txt
3) cp .env.example .env and edit as needed
4) Place drug label PDFs into data/pdfs
5) Run server: uvicorn backend.main:app --host 0.0.0.0 --port 12000 --proxy-headers
6) Open frontend at / (served by FastAPI) on the provided host/port

Security notes
- Passwords hashed with bcrypt
- JWT tokens signed with SECRET_KEY
- PDFs uploaded and processed only on server (no UI upload)
- Responses restricted to info found in documents; includes citations

Deployment
- Configure ALLOWED_ORIGINS to allowed web origins
- Set OPENAI_API_KEY for GenAI enhancement
- Ensure HTTPS termination at the proxy
