"""Assistant persona settings and the retrieval-augmented answer pipeline."""
from sqlalchemy.orm import Session

from . import llm
from .db import Setting
from .rag import Hit, index

DEFAULT_SETTINGS = {
    "assistant_name": "Neuron",
    "business_name": "Villa Santa Teresa",
    "welcome_message": (
        "Your 24/7 virtual concierge for Villa Santa Teresa. Ask me about check-in, Wi-Fi, "
        "amenities, house rules or things to do nearby."
    ),
    "extra_instructions": "",
}

# The model is told to use this exact phrase when the documents do not cover a question,
# which is how knowledge gaps are detected.
NO_ANSWER_PHRASE = "I don't have that information"


def get_settings(db: Session) -> dict:
    stored = {s.key: s.value for s in db.query(Setting).all()}
    return {k: stored.get(k, v) for k, v in DEFAULT_SETTINGS.items()}


def save_settings(db: Session, values: dict) -> dict:
    for key, value in values.items():
        if key not in DEFAULT_SETTINGS or value is None:
            continue
        row = db.get(Setting, key)
        if row:
            row.value = value
        else:
            db.add(Setting(key=key, value=value))
    db.commit()
    return get_settings(db)


def _system_prompt(settings: dict, hits: list[Hit]) -> str:
    if hits:
        context = "\n\n".join(f"[Source: {h.filename}]\n{h.text}" for h in hits)
    else:
        context = "(no relevant documents were found)"
    extra = settings["extra_instructions"].strip()
    return f"""You are {settings['assistant_name']}, the friendly customer-support assistant for \
{settings['business_name']}.

Answer the guest's question using ONLY the information in the knowledge base excerpts below.
Rules:
- If the excerpts do not contain the answer, reply with exactly: "{NO_ANSWER_PHRASE} in my \
documents." and then suggest contacting the {settings['business_name']} team. Never invent \
details such as prices, times, phone numbers or policies.
- Greetings and small talk may be answered briefly and warmly without the excerpts.
- Be concise: short paragraphs or bullet points.
- Reply in the same language the guest writes in.
- Do not mention "excerpts", "context" or "documents provided to you"; just answer naturally.
{('Additional instructions from the business:' + chr(10) + extra) if extra else ''}

Knowledge base excerpts:
{context}"""


def condense_question(history: list[dict], question: str) -> str:
    """Rewrite a follow-up ("and checkout?") into a standalone search query."""
    if not history:
        return question
    transcript = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in history[-6:])
    prompt = [
        {"role": "system", "content": (
            "Rewrite the user's latest message as a single standalone question that can be "
            "understood without the conversation. Do NOT answer it. Output only the question."
        )},
        {"role": "user", "content": f"Conversation:\n{transcript}\n\nLatest message: {question}"},
    ]
    try:
        rewritten = llm.complete(prompt, max_tokens=80).strip().strip('"')
        return rewritten or question
    except llm.LLMError:
        return question


def retrieve(history: list[dict], question: str) -> tuple[str, list[Hit]]:
    standalone = condense_question(history, question)
    # Search with both forms: the rewrite fixes pronouns, the original keeps exact keywords.
    hits = index.search(f"{standalone} {question}", k=4)
    return standalone, hits


def build_messages(settings: dict, hits: list[Hit], history: list[dict], question: str) -> list[dict]:
    msgs = [{"role": "system", "content": _system_prompt(settings, hits)}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-8:]]
    msgs.append({"role": "user", "content": question})
    return msgs


def is_unanswered(answer: str) -> bool:
    a = answer.lower().replace("’", "'")
    return NO_ANSWER_PHRASE.lower() in a or "do not have that information" in a
