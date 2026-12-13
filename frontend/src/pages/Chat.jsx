import { useCallback, useEffect, useRef, useState } from "react";
import TopBar from "../components/TopBar";
import Markdown from "../components/Markdown";
import { api, streamChat } from "../api";
import { useAuth } from "../auth";
import logo from "../logo.png";

const SUGGESTIONS = [
  "What's the Wi-Fi password?",
  "What time is check-in and check-out?",
  "Are pets allowed?",
  "What can we do nearby?",
];

function Message({ m, onFeedback }) {
  if (m.role === "user") return <div className="msg user"><div className="msg-body">{m.content}</div></div>;
  return (
    <div className={`msg bot${m.unanswered ? " gap" : ""}`}>
      <img className="avatar" src={logo} alt="" />
      <div className="msg-body">
        {m.content ? <Markdown text={m.content} /> : <span className="typing"><i /><i /><i /></span>}
        {m.streaming && m.content && <span className="caret" />}
        {!m.streaming && m.id && (
          <div className="msg-meta">
            {m.sources?.map((s) => <span className="chip" key={s} title="Answer based on this document">📄 {s}</span>)}
            {m.unanswered && <span className="chip warn" title="Logged for the admin as a knowledge gap">Not in documents</span>}
            <span className="spacer" />
            <button className={`fb${m.feedback === 1 ? " on" : ""}`} title="Helpful" onClick={() => onFeedback(m, 1)}>👍</button>
            <button className={`fb${m.feedback === -1 ? " on" : ""}`} title="Not helpful" onClick={() => onFeedback(m, -1)}>👎</button>
          </div>
        )}
      </div>
    </div>
  );
}

export default function Chat() {
  const { user } = useAuth();
  const [cfg, setCfg] = useState(null);
  const [convs, setConvs] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sideOpen, setSideOpen] = useState(false);
  const skipLoad = useRef(false);
  const endRef = useRef(null);

  const loadConvs = useCallback(() => api("/conversations").then(setConvs).catch(() => {}), []);

  useEffect(() => {
    api("/public/config").then(setCfg).catch(() => {});
    loadConvs();
  }, [loadConvs]);

  useEffect(() => {
    if (skipLoad.current) {
      skipLoad.current = false;
      return;
    }
    if (!activeId) {
      setMessages([]);
      return;
    }
    api(`/conversations/${activeId}/messages`).then(setMessages).catch((e) => setError(e.message));
  }, [activeId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const updateLast = (fn) => setMessages((ms) => [...ms.slice(0, -1), fn(ms[ms.length - 1])]);

  const send = async (text) => {
    const q = (text ?? input).trim();
    if (!q || busy) return;
    setInput("");
    setError("");
    setBusy(true);
    setMessages((ms) => [...ms, { role: "user", content: q }, { role: "assistant", content: "", streaming: true }]);
    try {
      await streamChat({ message: q, conversation_id: activeId }, (ev) => {
        if (ev.type === "meta" && ev.conversation_id !== activeId) {
          skipLoad.current = true;
          setActiveId(ev.conversation_id);
        } else if (ev.type === "token") {
          updateLast((m) => ({ ...m, content: m.content + ev.text }));
        } else if (ev.type === "error") {
          setError("The language model is unavailable right now. Please try again shortly.");
        } else if (ev.type === "done") {
          updateLast(() => ev.message);
        }
      });
      loadConvs();
    } catch (e) {
      setError(e.message);
      setMessages((ms) => ms.slice(0, -1));
    } finally {
      setBusy(false);
    }
  };

  const feedback = async (m, value) => {
    const next = m.feedback === value ? 0 : value;
    await api(`/messages/${m.id}/feedback`, { method: "POST", body: { value: next } }).catch(() => {});
    setMessages((ms) => ms.map((x) => (x.id === m.id ? { ...x, feedback: next || null } : x)));
  };

  const removeConv = async (id) => {
    if (!window.confirm("Delete this conversation?")) return;
    await api(`/conversations/${id}`, { method: "DELETE" });
    if (id === activeId) setActiveId(null);
    loadConvs();
  };

  const pick = (id) => {
    if (busy) return;
    setActiveId(id);
    setSideOpen(false);
  };

  const name = cfg?.assistant_name || "Neuron";

  return (
    <div className="app-shell">
      <TopBar />
      <div className="chat-layout">
        <aside className={`sidebar${sideOpen ? " open" : ""}`}>
          <button className="btn block" onClick={() => pick(null)} disabled={busy}>＋ New conversation</button>
          <div className="conv-list">
            {convs.length === 0 && <p className="muted small pad">No conversations yet.</p>}
            {convs.map((c) => (
              <div key={c.id} className={`conv${c.id === activeId ? " active" : ""}`} onClick={() => pick(c.id)}>
                <span className="conv-title">{c.title}</span>
                <button
                  className="conv-del"
                  title="Delete"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeConv(c.id);
                  }}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        </aside>

        <main className="chat-main">
          <button className="side-toggle" onClick={() => setSideOpen(!sideOpen)}>☰ Conversations</button>
          <div className="messages">
            {messages.length === 0 ? (
              <div className="welcome">
                <img src={logo} alt="" />
                <h2>Hi {user?.first_name || "there"}, I’m {name}</h2>
                <p>{cfg?.welcome_message}</p>
                <div className="suggestions">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} className="suggestion" onClick={() => send(s)}>{s}</button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, i) => <Message key={m.id ?? `tmp-${i}`} m={m} onFeedback={feedback} />)
            )}
            <div ref={endRef} />
          </div>

          {error && <div className="alert error inline">{error}</div>}
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <textarea
              rows={1}
              placeholder={`Message ${name}…`}
              value={input}
              maxLength={2000}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <button className="send" disabled={busy || !input.trim()} aria-label="Send">
              {busy ? <span className="spinner sm light" /> : "➤"}
            </button>
          </form>
          <p className="disclaimer">
            {name} answers from {cfg?.business_name || "the business"}’s documents and can make mistakes.
          </p>
        </main>
      </div>
    </div>
  );
}
