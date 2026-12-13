import { useCallback, useEffect, useRef, useState } from "react";
import TopBar from "../components/TopBar";
import { api } from "../api";
import { useAuth } from "../auth";

const fmtDate = (s) => new Date(s).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
const fmtSize = (b) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

function Insights() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/admin/insights").then(setData).catch((e) => setErr(e.message));
  }, []);
  if (err) return <div className="alert error">{err}</div>;
  if (!data) return <span className="spinner" />;
  const t = data.totals;
  const stats = [
    ["Answer rate", t.answer_rate == null ? "—" : `${t.answer_rate}%`, "answered from documents"],
    ["Questions", t.questions, `${t.conversations} conversations`],
    ["Accounts", t.users, "registered users"],
    ["Documents", t.documents, "in the knowledge base"],
    ["Feedback", `👍 ${t.helpful} · 👎 ${t.not_helpful}`, "answer ratings"],
  ];
  return (
    <>
      <div className="stats">
        {stats.map(([label, value, sub]) => (
          <div className="stat" key={label}>
            <div className="stat-label">{label}</div>
            <div className="stat-value">{value}</div>
            <div className="stat-sub">{sub}</div>
          </div>
        ))}
      </div>
      <p className="muted small">Model: {data.llm.provider} / {data.llm.model}</p>

      <div className="panel">
        <h3>Knowledge gaps</h3>
        <p className="muted small">
          Questions the assistant couldn’t answer from your documents. Add a document covering these to close the gap.
        </p>
        {data.knowledge_gaps.length === 0 ? (
          <p className="empty">No gaps yet. 🎉</p>
        ) : (
          <table className="table">
            <thead><tr><th>Question</th><th>When</th></tr></thead>
            <tbody>
              {data.knowledge_gaps.map((g) => (
                <tr key={g.id}><td>{g.question}</td><td className="nowrap">{fmtDate(g.created_at)}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="panel">
        <h3>Answers rated 👎</h3>
        {data.negative_feedback.length === 0 ? (
          <p className="empty">No negative feedback.</p>
        ) : (
          <table className="table">
            <thead><tr><th>Question</th><th>Answer given</th><th>When</th></tr></thead>
            <tbody>
              {data.negative_feedback.map((g) => (
                <tr key={g.id}>
                  <td>{g.question}</td>
                  <td className="clip">{g.answer}</td>
                  <td className="nowrap">{fmtDate(g.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}

function Documents() {
  const [docs, setDocs] = useState([]);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [preview, setPreview] = useState(null);
  const fileRef = useRef(null);

  const load = useCallback(() => api("/admin/documents").then(setDocs).catch((e) => setMsg({ err: e.message })), []);
  useEffect(() => {
    load();
  }, [load]);

  const upload = async (files) => {
    if (!files?.length) return;
    setBusy(true);
    setMsg(null);
    const results = [];
    for (const f of files) {
      const form = new FormData();
      form.append("file", f);
      try {
        const d = await api("/admin/documents", { method: "POST", form });
        results.push(`✓ ${d.filename} (${d.chunks} sections indexed)`);
      } catch (e) {
        results.push(`✗ ${f.name}: ${e.message}`);
      }
    }
    setMsg({ ok: results.join("\n") });
    setBusy(false);
    if (fileRef.current) fileRef.current.value = "";
    load();
  };

  const remove = async (d) => {
    if (!window.confirm(`Remove "${d.filename}" from the knowledge base?`)) return;
    await api(`/admin/documents/${d.id}`, { method: "DELETE" }).catch((e) => setMsg({ err: e.message }));
    load();
  };

  const view = async (d) => setPreview(await api(`/admin/documents/${d.id}`));

  return (
    <>
      <div
        className={`dropzone${drag ? " drag" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          upload([...e.dataTransfer.files]);
        }}
        onClick={() => fileRef.current?.click()}
      >
        <input ref={fileRef} type="file" multiple accept=".pdf,.txt,.md" hidden onChange={(e) => upload([...e.target.files])} />
        {busy ? <span className="spinner" /> : <div className="dz-icon">⬆</div>}
        <strong>Drop files here or click to upload</strong>
        <span className="muted small">PDF, TXT or Markdown, up to 10 MB. Indexed instantly.</span>
      </div>
      {msg?.ok && <pre className="alert ok">{msg.ok}</pre>}
      {msg?.err && <div className="alert error">{msg.err}</div>}

      <div className="panel">
        <h3>Knowledge base ({docs.length})</h3>
        {docs.length === 0 ? (
          <p className="empty">No documents. The assistant can’t answer anything until you upload one.</p>
        ) : (
          <table className="table">
            <thead><tr><th>Document</th><th>Sections</th><th>Size</th><th>Added</th><th /></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td><button className="link" onClick={() => view(d)}>📄 {d.filename}</button></td>
                  <td>{d.chunks}</td>
                  <td>{fmtSize(d.size_bytes)}</td>
                  <td className="nowrap">{fmtDate(d.created_at)}</td>
                  <td className="right"><button className="btn danger sm" onClick={() => remove(d)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {preview && (
        <div className="modal-bg" onClick={() => setPreview(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>{preview.filename}</h3>
              <button className="btn ghost sm" onClick={() => setPreview(null)}>Close</button>
            </div>
            <p className="muted small">What the assistant reads: {preview.chunks} indexed sections.</p>
            <div className="chunks">
              {preview.chunk_texts.map((c, i) => <pre key={i} className="chunk">{c}</pre>)}
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function AssistantSettings() {
  const [s, setS] = useState(null);
  const [status, setStatus] = useState(null);
  useEffect(() => {
    api("/admin/settings").then(setS);
  }, []);
  if (!s) return <span className="spinner" />;
  const set = (k) => (e) => setS({ ...s, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    try {
      setS(await api("/admin/settings", { method: "PUT", body: s }));
      setStatus({ ok: "Saved. Changes apply to the next message." });
    } catch (err) {
      setStatus({ err: err.message });
    }
  };
  return (
    <form className="panel form" onSubmit={save}>
      <div className="row2">
        <label>Assistant name<input required value={s.assistant_name} onChange={set("assistant_name")} /></label>
        <label>Business name<input required value={s.business_name} onChange={set("business_name")} /></label>
      </div>
      <label>
        Welcome message
        <textarea rows={3} value={s.welcome_message} onChange={set("welcome_message")} />
        <small className="muted">Shown to guests when they start a new conversation.</small>
      </label>
      <label>
        Extra instructions
        <textarea
          rows={5}
          value={s.extra_instructions}
          onChange={set("extra_instructions")}
          placeholder="e.g. Keep answers under 3 sentences. For late check-out requests, ask guests to WhatsApp the host."
        />
        <small className="muted">Added to the assistant’s instructions. Answers still come only from your documents.</small>
      </label>
      {status?.ok && <div className="alert ok">{status.ok}</div>}
      {status?.err && <div className="alert error">{status.err}</div>}
      <button className="btn">Save settings</button>
    </form>
  );
}

function Users() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState([]);
  const [err, setErr] = useState("");
  const load = useCallback(() => api("/admin/users").then(setUsers).catch((e) => setErr(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);
  const toggle = async (u) => {
    const role = u.role === "admin" ? "user" : "admin";
    if (!window.confirm(`Make ${u.email} ${role === "admin" ? "an admin" : "a regular user"}?`)) return;
    await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role } }).catch((e) => setErr(e.message));
    load();
  };
  return (
    <div className="panel">
      <h3>Users ({users.length})</h3>
      {err && <div className="alert error">{err}</div>}
      <table className="table">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Chats</th><th>Joined</th><th /></tr></thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.id}>
              <td>{`${u.first_name} ${u.last_name}`.trim() || "—"}</td>
              <td>{u.email}</td>
              <td><span className={`badge ${u.role}`}>{u.role}</span></td>
              <td>{u.conversations}</td>
              <td className="nowrap">{fmtDate(u.created_at)}</td>
              <td className="right">
                {u.id !== me.id && (
                  <button className="btn ghost sm" onClick={() => toggle(u)}>
                    {u.role === "admin" ? "Make user" : "Make admin"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const TABS = [
  ["insights", "Insights", Insights],
  ["docs", "Knowledge base", Documents],
  ["assistant", "Assistant", AssistantSettings],
  ["users", "Users", Users],
];

export default function Admin() {
  const [tab, setTab] = useState("insights");
  const Current = TABS.find((t) => t[0] === tab)[2];
  return (
    <div className="app-shell">
      <TopBar />
      <div className="admin">
        <div className="admin-head">
          <h1>Admin console</h1>
          <div className="tabs">
            {TABS.map(([id, label]) => (
              <button key={id} className={`tab${tab === id ? " active" : ""}`} onClick={() => setTab(id)}>{label}</button>
            ))}
          </div>
        </div>
        <Current />
      </div>
    </div>
  );
}
