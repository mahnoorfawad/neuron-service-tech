import json
import os
import tempfile

# Configure an isolated environment BEFORE the app is imported.
_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATA_DIR": _tmp, "DATABASE_URL": "", "SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256",
    "ADMIN_EMAIL": "admin@example.com", "ADMIN_PASSWORD": "admin-pass-123",
    "SEED_DEMO": "true", "LLM_PROVIDER": "groq", "GROQ_API_KEY": "test",
    "FRONTEND_DIST": os.path.join(_tmp, "no-dist"),
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm, rag  # noqa: E402
from app.main import app  # noqa: E402

captured: dict = {}


def fake_stream(messages, **_):
    captured["messages"] = messages
    system = messages[0]["content"]
    reply = ("The Wi-Fi password is PuraVida123." if "PuraVida123" in system
             else "I don't have that information in my documents.")
    for word in reply.split(" "):
        yield word + " "


@pytest.fixture(scope="module")
def client():
    llm.stream = fake_stream
    llm.complete = lambda messages, **_: messages[-1]["content"].split("Latest message: ")[-1]
    with TestClient(app) as c:
        yield c


def _register(client, email="guest@example.com"):
    r = client.post("/api/auth/register", json={
        "first_name": "Ana", "last_name": "G", "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _admin(client):
    r = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin-pass-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _events(resp):
    return [json.loads(line[5:]) for line in resp.text.splitlines() if line.startswith("data:")]


def test_health_and_seed(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["chunks_indexed"] > 0


def test_chunking_and_retrieval():
    chunks = rag.chunk_text("line one\n" * 300, size=200, overlap=40)
    assert len(chunks) > 1 and all(len(c) <= 260 for c in chunks)
    hits = rag.index.search("what is the wifi password")
    assert hits and "PuraVida123" in hits[0].text
    assert rag.index.search("check-out time")[0].filename == "Villa_Santa_Teresa.pdf"


def test_auth_flow(client):
    h = _register(client)
    assert client.get("/api/auth/me", headers=h).json()["role"] == "user"
    assert client.post("/api/auth/register", json={
        "first_name": "X", "email": "guest@example.com", "password": "password123"}).status_code == 409
    assert client.post("/api/auth/login", json={
        "email": "guest@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_admin_routes_are_protected(client):
    h = _register(client, "plain@example.com")
    assert client.get("/api/admin/users", headers=h).status_code == 403
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/users", headers=_admin(client)).status_code == 200


def test_chat_grounded_answer_and_history(client):
    h = _register(client, "chatter@example.com")
    r = client.post("/api/chat", json={"message": "What is the wifi password?"}, headers=h)
    ev = _events(r)
    assert ev[0]["type"] == "meta" and ev[0]["sources"] == ["Villa_Santa_Teresa.pdf"]
    done = ev[-1]["message"]
    assert "PuraVida123" in done["content"] and not done["unanswered"]
    conv_id = ev[0]["conversation_id"]

    msgs = client.get(f"/api/conversations/{conv_id}/messages", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]

    # follow-up in the same conversation carries history to the model
    client.post("/api/chat", json={"message": "thanks!", "conversation_id": conv_id}, headers=h)
    assert any(m["role"] == "assistant" for m in captured["messages"][1:-1])

    # feedback
    assert client.post(f"/api/messages/{done['id']}/feedback", json={"value": -1}, headers=h).status_code == 200

    # other users can't read it
    other = _register(client, "other@example.com")
    assert client.get(f"/api/conversations/{conv_id}/messages", headers=other).status_code == 404


def test_knowledge_gap_logged(client):
    h = _register(client, "gap@example.com")
    ev = _events(client.post("/api/chat", json={"message": "Is there a sauna?"}, headers=h))
    assert ev[-1]["message"]["unanswered"] is True
    ins = client.get("/api/admin/insights", headers=_admin(client)).json()
    assert any(g["question"] == "Is there a sauna?" for g in ins["knowledge_gaps"])
    assert ins["totals"]["not_helpful"] >= 1


def test_document_upload_and_delete(client):
    a = _admin(client)
    content = b"Parking: Free private parking for two cars is available behind the villa gate."
    r = client.post("/api/admin/documents", headers=a,
                    files={"file": ("parking.txt", content, "text/plain")})
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert rag.index.search("where can I park my car")[0].filename == "parking.txt"
    assert client.post("/api/admin/documents", headers=a,
                       files={"file": ("parking.txt", content, "text/plain")}).status_code == 409
    assert client.post("/api/admin/documents", headers=a,
                       files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
    assert client.delete(f"/api/admin/documents/{doc_id}", headers=a).status_code == 204
    assert all(h.filename != "parking.txt" for h in rag.index.search("parking car"))


def test_settings_update(client):
    a = _admin(client)
    r = client.put("/api/admin/settings", headers=a, json={"assistant_name": "Luna"})
    assert r.json()["assistant_name"] == "Luna"
    assert client.get("/api/public/config").json()["assistant_name"] == "Luna"


def test_index_refreshes_after_change_in_another_process(client):
    from app.db import Chunk, Document, SessionLocal
    with SessionLocal() as s:  # write directly, bypassing ingest(), like another instance would
        s.add(Document(filename="spa.txt", size_bytes=10,
                       chunks=[Chunk(idx=0, text="The sauna opens daily at 7 AM.")]))
        s.commit()
        assert all(h.filename != "spa.txt" for h in rag.index.search("sauna"))
        rag.index.ensure_fresh(s)
    assert rag.index.search("sauna")[0].filename == "spa.txt"
