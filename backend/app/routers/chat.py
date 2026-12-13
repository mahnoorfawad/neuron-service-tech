import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import assistant, llm
from ..db import Conversation, Message, SessionLocal, User, get_db, utcnow
from ..rag import index
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger("nst.chat")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None


class FeedbackIn(BaseModel):
    value: int = Field(ge=-1, le=1)  # 1 = helpful, -1 = not helpful, 0 = clear


def message_out(m: Message) -> dict:
    return {
        "id": m.id, "role": m.role, "content": m.content, "sources": json.loads(m.sources or "[]"),
        "unanswered": m.unanswered, "feedback": m.feedback, "created_at": m.created_at.isoformat(),
    }


def _own_conversation(db: Session, user: User, conv_id: int) -> Conversation:
    conv = db.get(Conversation, conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = (db.query(Conversation).filter(Conversation.user_id == user.id)
             .order_by(Conversation.updated_at.desc()).all())
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()} for c in convs]


@router.get("/conversations/{conv_id}/messages")
def get_messages(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _own_conversation(db, user, conv_id)
    return [message_out(m) for m in conv.messages]


@router.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own_conversation(db, user, conv_id))
    db.commit()


@router.post("/messages/{msg_id}/feedback")
def feedback(msg_id: int, body: FeedbackIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    msg = db.get(Message, msg_id)
    if not msg or msg.role != "assistant" or msg.conversation.user_id != user.id:
        raise HTTPException(404, "Message not found")
    msg.feedback = body.value or None
    db.commit()
    return {"ok": True}


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@router.post("/chat")
def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Answer a question, streamed as Server-Sent Events.

    Events: {"type":"meta", conversation_id, title, sources} -> {"type":"token", text}* ->
    {"type":"done", message} | {"type":"error", message}
    """
    question = body.message.strip()
    if body.conversation_id:
        conv = _own_conversation(db, user, body.conversation_id)
    else:
        title = question if len(question) <= 60 else question[:57].rstrip() + "..."
        conv = Conversation(user_id=user.id, title=title)
        db.add(conv)
        db.flush()

    history = [{"role": m.role, "content": m.content} for m in conv.messages]
    db.add(Message(conversation_id=conv.id, role="user", content=question))
    conv.updated_at = utcnow()
    db.commit()
    conv_id, conv_title = conv.id, conv.title
    settings = assistant.get_settings(db)
    index.ensure_fresh(db)

    def generate():
        answer, sources, failed = "", [], False
        try:
            _, hits = assistant.retrieve(history, question)
            sources = list(dict.fromkeys(h.filename for h in hits))
            yield _sse({"type": "meta", "conversation_id": conv_id, "title": conv_title,
                        "sources": sources})
            for token in llm.stream(assistant.build_messages(settings, hits, history, question)):
                answer += token
                yield _sse({"type": "token", "text": token})
        except llm.LLMError as e:
            log.error("LLM failure: %s", e)
            failed = True
            if not answer:
                answer = ("Sorry, I'm having trouble reaching my language model right now. "
                          "Please try again in a moment.")
            yield _sse({"type": "error", "message": str(e), "conversation_id": conv_id})

        unanswered = not failed and assistant.is_unanswered(answer)
        with SessionLocal() as s:
            msg = Message(
                conversation_id=conv_id, role="assistant", content=answer.strip(),
                sources=json.dumps([] if unanswered else sources), unanswered=unanswered,
            )
            s.add(msg)
            s.commit()
            yield _sse({"type": "done", "message": message_out(msg)})

    return StreamingResponse(
        generate(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
