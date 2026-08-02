import os
from fastapi import FastAPI, Depends, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional

from backend.database import engine, Base, get_db, SessionLocal
from backend.models import ChatSession, ChatMessage
import backend.rag as rag
import backend.llm as llm

# Create tables
Base.metadata.create_all(bind=engine)

# Initialize RAG index (does nothing if already indexed)
try:
    rag.initialize_index()
except Exception as e:
    print(f"Failed to auto-initialize RAG index: {e}")

app = FastAPI(title="The Lenny Growth Assistant API")

# Enable CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

# Settings storage (in-memory for simple dynamic config)
class Settings:
    def __init__(self):
        self.provider = llm.LLM_PROVIDER
        self.openai_model = llm.OPENAI_MODEL
        self.gemini_model = llm.GEMINI_MODEL
        self.anthropic_model = llm.ANTHROPIC_MODEL
        self._ollama_model = None

    @property
    def ollama_model(self):
        if self._ollama_model is None:
            self._ollama_model = llm.get_default_ollama_model()
        return self._ollama_model

    @ollama_model.setter
    def ollama_model(self, value):
        self._ollama_model = value

active_settings = Settings()

# Request schemas
class SessionCreate(BaseModel):
    title: Optional[str] = None

class ChatRequest(BaseModel):
    message: str
    stream: bool = True

class SettingsUpdate(BaseModel):
    provider: str
    ollama_model: Optional[str] = None
    openai_model: Optional[str] = None
    gemini_model: Optional[str] = None
    anthropic_model: Optional[str] = None

@app.get("/api/settings")
def get_settings():
    return {
        "provider": active_settings.provider,
        "ollama_model": active_settings.ollama_model,
        "openai_model": active_settings.openai_model,
        "gemini_model": active_settings.gemini_model,
        "anthropic_model": active_settings.anthropic_model,
        "ollama_url": llm.OLLAMA_URL,
        "available_ollama_models": llm.get_available_ollama_models(),
        # Check keys presence
        "has_openai_key": bool(llm.OPENAI_API_KEY),
        "has_gemini_key": bool(llm.GEMINI_API_KEY),
        "has_anthropic_key": bool(llm.ANTHROPIC_API_KEY)
    }

@app.post("/api/settings")
def update_settings(payload: SettingsUpdate):
    if payload.provider not in ["ollama", "openai", "gemini", "anthropic"]:
        raise HTTPException(status_code=400, detail="Invalid provider")
        
    active_settings.provider = payload.provider
    if payload.ollama_model:
        active_settings.ollama_model = payload.ollama_model
    if payload.openai_model:
        active_settings.openai_model = payload.openai_model
    if payload.gemini_model:
        active_settings.gemini_model = payload.gemini_model
    if payload.anthropic_model:
        active_settings.anthropic_model = payload.anthropic_model
        
    return {"status": "success", "settings": get_settings()}

@app.post("/api/sessions")
def create_session(payload: SessionCreate = None, db: Session = Depends(get_db)):
    title = payload.title if (payload and payload.title) else "New Conversation"
    new_sess = ChatSession(title=title)
    db.add(new_sess)
    db.commit()
    db.refresh(new_sess)
    return {
        "id": new_sess.id,
        "title": new_sess.title,
        "created_at": new_sess.created_at.isoformat()
    }

@app.get("/api/sessions")
def list_sessions(db: Session = Depends(get_db)):
    sessions = db.query(ChatSession).order_by(ChatSession.created_at.desc()).all()
    return [
        {
            "id": s.id,
            "title": s.title,
            "created_at": s.created_at.isoformat()
        } for s in sessions
    ]

@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()
    return {"status": "success"}

@app.get("/api/sessions/{session_id}/messages")
def get_messages(session_id: str, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()).all()
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat()
        } for m in messages
    ]

@app.post("/api/sessions/{session_id}/chat")
def chat(session_id: str, request: ChatRequest, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    user_message_text = request.message
    
    # Update session title if it was the default "New Conversation"
    if session.title == "New Conversation":
        session.title = user_message_text[:40] + ("..." if len(user_message_text) > 40 else "")
        db.add(session)
        db.commit()
        
    # Save user message to database
    user_msg = ChatMessage(session_id=session_id, role="user", content=user_message_text)
    db.add(user_msg)
    db.commit()
    
    # 1. RAG Transcript Search
    # We retrieve the top 5 chunks matching the query
    search_results = rag.search_transcripts(user_message_text, limit=5)
    
    # Format context
    context_parts = []
    citations = []
    for idx, r in enumerate(search_results):
        context_parts.append(
            f"Source [{idx+1}]: Episode '{r['episode_title']}' with {r['guest']}\n"
            f"Speakers: {r['speakers']}\n"
            f"Content:\n{r['text']}\n"
        )
        citations.append({
            "guest": r["guest"],
            "episode_title": r["episode_title"]
        })
        
    context_text = "\n---\n".join(context_parts) if context_parts else "No transcripts found matching this query."
    
    # 2. Get history from DB
    history_messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc()).all()
    formatted_history = [{"role": m.role, "content": m.content} for m in history_messages[:-1]] # exclude the newly added user message as it will be appended manually or treated as the current turn
    formatted_history.append({"role": "user", "content": user_message_text})
    
    # Determine the model based on current provider settings
    provider = active_settings.provider
    if provider == "ollama":
        os.environ["OLLAMA_MODEL"] = active_settings.ollama_model
    elif provider == "openai":
        os.environ["OPENAI_MODEL"] = active_settings.openai_model
    elif provider == "gemini":
        os.environ["GEMINI_MODEL"] = active_settings.gemini_model
    elif provider == "anthropic":
        os.environ["ANTHROPIC_MODEL"] = active_settings.anthropic_model

    # 3. Stream Response
    def response_generator():
        accumulated_text = []
        try:
            # Call LLM generator
            generator = llm.generate_chat_response(
                messages=formatted_history,
                context=context_text,
                provider=provider,
                stream=True
            )
            for chunk in generator:
                accumulated_text.append(chunk)
                yield chunk
                
            # Stream complete! Now save assistant message to DB
            full_reply = "".join(accumulated_text)
            
            # We open a new db session for saving to database to avoid connection issues on background yield
            db_save = SessionLocal()
            try:
                assistant_msg = ChatMessage(session_id=session_id, role="assistant", content=full_reply)
                db_save.add(assistant_msg)
                db_save.commit()
            except Exception as ex:
                print(f"Error saving assistant message to db: {ex}")
            finally:
                db_save.close()
        except Exception as e:
            err_msg = f"\n[Generation Error: {e}]"
            yield err_msg
            
    if request.stream:
        return StreamingResponse(response_generator(), media_type="text/plain")
    else:
        # Non-streaming fallback
        full_reply_text = "".join(list(response_generator()))
        return {"role": "assistant", "content": full_reply_text}

# Serve static files from frontend folder
@app.get("/")
def serve_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Lenny Growth Assistant backend API is running. Frontend static directory not found."}

if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
