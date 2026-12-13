from pathlib import PurePath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import assistant, config
from ..db import Chunk, Conversation, Document, Message, User, get_db
from ..rag import SUPPORTED_EXTENSIONS, index, ingest
from ..security import require_admin
from .auth import user_out

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def doc_out(d: Document, chunk_count: int) -> dict:
    return {"id": d.id, "filename": d.filename, "size_bytes": d.size_bytes,
            "chunks": chunk_count, "created_at": d.created_at.isoformat()}


# --- knowledge base -------------------------------------------------------------------------

@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    rows = (db.query(Document, func.count(Chunk.id)).outerjoin(Chunk)
            .group_by(Document.id).order_by(Document.created_at.desc()).all())
    return [doc_out(d, n) for d, n in rows]


@router.post("/documents", status_code=201)
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    filename = PurePath(file.filename or "").name.strip()
    ext = PurePath(filename).suffix.lower()
    if not filename or ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
    data = await file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_MB} MB")
    if db.query(Document).filter(Document.filename == filename).first():
        raise HTTPException(409, f"'{filename}' is already in the knowledge base. Delete it first to replace it.")
    try:
        doc = ingest(db, filename, data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:  # corrupt PDF etc.
        raise HTTPException(422, f"Could not read this file: {e}")
    return doc_out(doc, len(doc.chunks))


@router.get("/documents/{doc_id}")
def document_detail(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return {**doc_out(doc, len(doc.chunks)), "chunk_texts": [c.text for c in doc.chunks]}


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    db.delete(doc)
    db.commit()
    index.rebuild(db)


# --- users ----------------------------------------------------------------------------------

class RoleIn(BaseModel):
    role: str = Field(pattern="^(admin|user)$")


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    counts = dict(db.query(Conversation.user_id, func.count(Conversation.id))
                  .group_by(Conversation.user_id).all())
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [{**user_out(u), "conversations": counts.get(u.id, 0)} for u in users]


@router.patch("/users/{user_id}")
def set_role(user_id: int, body: RoleIn, admin: User = Depends(require_admin),
             db: Session = Depends(get_db)):
    if user_id == admin.id:
        raise HTTPException(400, "You can't change your own role")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    user.role = body.role
    db.commit()
    return user_out(user)


# --- assistant settings ---------------------------------------------------------------------

class SettingsIn(BaseModel):
    assistant_name: str | None = Field(default=None, min_length=1, max_length=60)
    business_name: str | None = Field(default=None, min_length=1, max_length=120)
    welcome_message: str | None = Field(default=None, max_length=1000)
    extra_instructions: str | None = Field(default=None, max_length=2000)


@router.get("/settings")
def read_settings(db: Session = Depends(get_db)):
    return assistant.get_settings(db)


@router.put("/settings")
def update_settings(body: SettingsIn, db: Session = Depends(get_db)):
    return assistant.save_settings(db, body.model_dump())


# --- insights -------------------------------------------------------------------------------

def _paired_questions(db: Session, filt) -> list[dict]:
    """Assistant messages matching `filt`, each with the user question that preceded it."""
    answers = (db.query(Message).filter(Message.role == "assistant", filt)
               .order_by(Message.id.desc()).limit(50).all())
    out = []
    for a in answers:
        q = (db.query(Message)
             .filter(Message.conversation_id == a.conversation_id, Message.role == "user",
                     Message.id < a.id)
             .order_by(Message.id.desc()).first())
        out.append({"id": a.id, "question": q.content if q else "", "answer": a.content,
                    "created_at": a.created_at.isoformat()})
    return out


@router.get("/insights")
def insights(db: Session = Depends(get_db)):
    assistant_msgs = db.query(Message).filter(Message.role == "assistant")
    total_answers = assistant_msgs.count()
    unanswered = assistant_msgs.filter(Message.unanswered.is_(True)).count()
    return {
        "totals": {
            "users": db.query(User).count(),
            "conversations": db.query(Conversation).count(),
            "questions": db.query(Message).filter(Message.role == "user").count(),
            "documents": db.query(Document).count(),
            "answer_rate": round(100 * (total_answers - unanswered) / total_answers) if total_answers else None,
            "helpful": assistant_msgs.filter(Message.feedback == 1).count(),
            "not_helpful": assistant_msgs.filter(Message.feedback == -1).count(),
        },
        "knowledge_gaps": _paired_questions(db, Message.unanswered.is_(True)),
        "negative_feedback": _paired_questions(db, Message.feedback == -1),
        "llm": {"provider": config.LLM_PROVIDER, "model": config.LLM_MODEL},
    }
