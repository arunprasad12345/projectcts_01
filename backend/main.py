import os
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from typing import List

from .config import ALLOWED_ORIGINS, PDF_FOLDER
from .database import Base, engine
from .models import User, ChatSession, ChatMessage
from .schemas import SignupRequest, LoginRequest, TokenResponse, ChatStartRequest, ChatContextInput, ChatMessageRequest, ChatResponse
from .auth import get_db, get_password_hash, verify_password, create_access_token, get_current_user
from .ingest import ingest_pdfs
from .retrieval import build_retriever, retrieve_with_pages
from .genai import generate_answer

app = FastAPI(title="Drug Info Chatbot")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# DB init
Base.metadata.create_all(bind=engine)

# Static files (frontend)
static_dir = os.path.join(os.path.dirname(__file__), '..', 'static')
app.mount("/", StaticFiles(directory=os.path.abspath(static_dir), html=True), name="static")

# State cache
_retriever = None
_retriever_meta = None

@app.on_event("startup")
def startup_event():
    global _retriever, _retriever_meta
    # Ensure PDFs are ingested
    from .database import SessionLocal
    db = SessionLocal()
    try:
        os.makedirs(PDF_FOLDER, exist_ok=True)
        ingest_pdfs(db)
        _retriever, _retriever_meta = build_retriever(db)
    finally:
        db.close()

# Auth endpoints
@app.post("/api/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    if db.query(User).filter((User.username == payload.username) | (User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Username or email already exists")
    user = User(email=payload.email, username=payload.username, password_hash=get_password_hash(payload.password))
    db.add(user)
    db.commit()
    token = create_access_token({"sub": user.username})
    return TokenResponse(access_token=token)

@app.post("/api/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    token = create_access_token({"sub": user.username})
    return TokenResponse(access_token=token)

# Chat endpoints
@app.post("/api/chat/start")
def chat_start(payload: ChatStartRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = ChatSession(user_id=user.id)
    db.add(session)
    db.flush()
    db.add(ChatMessage(session_id=session.id, role='system', content=f"disease={payload.disease}"))
    db.commit()
    return {"session_id": session.id, "prompt": "What is the age of the patient?"}

@app.post("/api/chat/context")
def chat_context(session_id: int, payload: ChatContextInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    # Save context
    db.add(ChatMessage(session_id=session.id, role='user', content=f"age={payload.age};days={payload.days_since_onset}"))
    db.commit()
    return {"prompt": "How many days ago did the symptoms start?"}

@app.post("/api/chat/message", response_model=ChatResponse)
def chat_message(session_id: int, payload: ChatMessageRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    global _retriever
    if not _retriever:
        from .retrieval import build_retriever
        _retriever, _ = build_retriever(db)
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == user.id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    # Get context
    disease = "unknown"
    age, days = None, None
    msgs = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).all()
    for m in msgs:
        if m.role == 'system' and m.content.startswith('disease='):
            disease = m.content.split('=',1)[1]
        if m.role == 'user' and 'age=' in m.content:
            parts = m.content.split(';')
            for p in parts:
                if p.startswith('age='):
                    try:
                        age = int(p.split('=',1)[1])
                    except Exception:
                        pass
                if p.startswith('days='):
                    try:
                        days = int(p.split('=',1)[1])
                    except Exception:
                        pass
    # If not captured yet, try to parse from this message
    if age is None:
        try:
            age = int(payload.message.strip())
        except Exception:
            pass
        if age is not None:
            db.add(ChatMessage(session_id=session.id, role='user', content=f"age={age}"))
            db.commit()
            return ChatResponse(reply="How many days ago did the symptoms start?", citations=[])
    if days is None and any(ch in payload.message for ch in list('0123456789')):
        try:
            days = int(''.join(ch for ch in payload.message if ch.isdigit()))
        except Exception:
            days = None
        if days is None:
            return ChatResponse(reply="Please provide days since symptom onset as a number.", citations=[])
    if age is None:
        return ChatResponse(reply="What is the age of the patient?", citations=[])
    if days is None:
        return ChatResponse(reply="How many days ago did the symptoms start?", citations=[])

    # Retrieve relevant pages and generate answer
    q = f"{disease} age {age} days since onset {days} dosage prescription"
    results = retrieve_with_pages(db, _retriever, None, q, k=5)
    ans = generate_answer(disease, age, days, results)
    # Save assistant message
    db.add(ChatMessage(session_id=session.id, role='assistant', content=ans['reply']))
    db.commit()
    return ChatResponse(reply=ans['reply'], citations=[{"doc_title": c['doc_title'], "page": c['page']} for c in ans['citations']])
