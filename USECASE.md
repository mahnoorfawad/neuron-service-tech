# Neuron Service Tech: Use Case

## 1. Problem

Small hospitality businesses, such as holiday villas, boutique hotels and guesthouses, answer the same guest questions over and over: *What's the Wi-Fi password? When is check-out? Can I bring my dog? Where's the nearest hospital?* The answers already exist in a guest guide (usually a PDF), but guests don't read it. They message the host at 11 PM instead.

The host loses hours a week to repetitive messages. Guests wait for answers that are already written down. Generic chatbots don't help, because they make up answers that aren't in the business's documents.

## 2. Solution

**Neuron Service Tech** turns a business's own documents into a **24/7 support assistant** ("Neuron") that answers guest questions **only from those documents** and says so when it doesn't know.

- The **business admin** uploads guest guides, house rules and FAQs (PDF, TXT or Markdown).
- **Guests** sign up and chat with the assistant in plain language, in any language they write in.
- Every answer is **grounded**: it is built from retrieved passages of the uploaded documents and shows which document it came from.
- Questions the assistant **could not answer** are logged as **knowledge gaps**, so the admin knows exactly which document to add or fix.

**Pilot tenant:** *Villa Santa Teresa* (Santa Teresa, Costa Rica), whose guest guide ships as demo content.

## 3. Actors

| Actor | Description | Goals |
|---|---|---|
| **Guest** | A person staying at, or planning to stay at, the property. | Get accurate answers instantly, any time, without searching a PDF. |
| **Admin (host / business owner)** | Runs the property and owns the documents. | Cut repetitive messages, control what the assistant knows and says, find out what guests ask that the docs don't cover. |
| **LLM provider** (system) | Groq cloud API, or a local Ollama model. | Generate the answer from the retrieved context. |

## 4. Use cases

### UC-1: Guest registers and signs in
1. Guest opens the site and selects **Get started**.
2. Guest enters name, email and password (at least 8 characters).
3. The system stores a **bcrypt-hashed** password, issues a JWT and opens the chat.

*Alternative:* the email is already registered, so the system shows an error and offers sign-in.

### UC-2: Guest asks a question (core flow)
1. Guest types *"what's the wifi password?"*.
2. If there is earlier conversation, the system rewrites the follow-up into a standalone question (e.g. *"and checkout?"* becomes *"What is the check-out time?"*).
3. The system retrieves the most relevant passages from the knowledge base (BM25 ranking).
4. The LLM answers using **only** those passages and streams the reply token by token.
5. The UI shows the answer with **source chips** (e.g. `Villa_Santa_Teresa.pdf`).
6. The exchange is saved to the guest's conversation history.

*Alternative (no answer):* nothing relevant is found, or the model states the docs don't cover it. The assistant says it doesn't know, suggests contacting the host, and logs the question as a **knowledge gap**.

### UC-3: Guest continues a past conversation
A guest can keep several conversations (titled automatically from the first question), pick up any of them from the sidebar, or delete one. History survives sign-out.

### UC-4: Guest rates an answer
Guest selects 👍 or 👎 on an assistant message. Ratings appear in the admin Insights page.

### UC-5: Admin manages the knowledge base
1. Admin opens **Knowledge base** and uploads `House_Rules.pdf`.
2. The system extracts the text, splits it into overlapping chunks, stores them and re-indexes immediately. No restart is needed.
3. Admin sees each document with its chunk count and upload date, and can **delete** outdated documents.

*Alternative:* the file type is not supported, or the file is empty or scanned with no text layer, so the system rejects it with a clear message.

### UC-6: Admin configures the assistant
Admin sets the **assistant name**, **business name**, **welcome message** and **extra instructions** (e.g. *"Always answer in a friendly tone; for late check-out direct guests to WhatsApp +506 …"*). Changes apply to the next message.

### UC-7: Admin reviews insights
Admin sees totals (users, conversations, messages, documents), the list of **unanswered questions** (knowledge gaps) and recent 👎 answers, then uploads or updates documents to close the gaps. This is the improvement loop that makes the assistant better every week.

### UC-8: Admin manages users
Admin sees all registered users with role and join date.

## 5. Requirements

### Functional
- **F1:** Email/password auth with roles `admin` and `user`. The first admin is created from environment variables.
- **F2:** Document ingestion: PDF, TXT and MD files up to 10 MB, chunked with overlap.
- **F3:** Grounded retrieval-augmented answers with source attribution.
- **F4:** History-aware question rewriting for follow-ups.
- **F5:** Streaming responses.
- **F6:** Multiple conversations per user, persisted.
- **F7:** Knowledge-gap logging and answer feedback.
- **F8:** Admin-editable assistant persona.
- **F9:** Swappable LLM: **Groq** (default for the cloud) or **local Ollama** (`llama3.2`, about 2 GB) for fully offline, private use.

### Non-functional
- **Security:** hashed passwords; JWT on every non-public endpoint; admin-only routes enforced **on the server**, not only hidden in the UI; no secrets in the repo.
- **Deployability:** one Docker image (API plus built SPA) that runs on free tiers (e.g. Render). SQLite by default; Postgres via `DATABASE_URL` for persistence.
- **Cost:** uses a free Groq tier or a local model; no paid embedding API is required.
- **Privacy:** with Ollama, no guest data leaves the machine.

## 6. Out of scope (v1)
- Multi-tenant (several businesses on one deployment). One deployment serves one business.
- OCR for scanned PDFs.
- Booking or payment actions. The assistant informs; it does not transact.
- Email, WhatsApp and social channel integrations.

## 7. Success metrics
- Over 80% of guest questions answered without a knowledge-gap flag.
- Median first-token latency under 2 s on Groq.
- Admin can add a document and get answers from it in under 1 minute.

## 8. What changed from the original prototype

| Original | Now |
|---|---|
| OpenAI (placeholder key) + OpenAI embeddings | Groq or local Ollama; BM25 retrieval with no embedding cost |
| Local MongoDB required | SQLite by default, Postgres optional |
| Plaintext passwords | bcrypt |
| Upload and user-list endpoints open to anyone | JWT + server-side admin role checks |
| "Admin" meant `username == "admin"` in the browser | Real `role` column |
| Hardcoded `localhost:8000` in the frontend | Same-origin API; one deployable image |
| Hardcoded secret key in the repo | `SECRET_KEY` from the environment |
| Single global chat per username | Multiple conversations per user |
| No sources, no feedback | Source chips, 👍/👎, knowledge-gap tracking |
