import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import logo from "../logo.png";

export default function AuthPage({ mode }) {
  const isRegister = mode === "register";
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);

  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/chat"} replace />;

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = isRegister ? form : { email: form.email, password: form.password };
      const res = await api(isRegister ? "/auth/register" : "/auth/login", { method: "POST", body });
      signIn(res);
      navigate(res.user.role === "admin" ? "/admin" : "/chat");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit}>
        <Link to="/" className="auth-logo"><img src={logo} alt="Neuron Service Tech" /></Link>
        <h1>{isRegister ? "Create your account" : "Welcome back"}</h1>
        <p className="muted">
          {isRegister ? "Start chatting with the assistant in seconds." : "Sign in to continue to your conversations."}
        </p>

        {isRegister && (
          <div className="row2">
            <label>First name<input required value={form.first_name} onChange={set("first_name")} autoComplete="given-name" /></label>
            <label>Last name<input value={form.last_name} onChange={set("last_name")} autoComplete="family-name" /></label>
          </div>
        )}
        <label>Email<input required type="email" value={form.email} onChange={set("email")} autoComplete="email" /></label>
        <label>
          Password
          <div className="pw">
            <input
              required
              type={show ? "text" : "password"}
              minLength={isRegister ? 8 : undefined}
              value={form.password}
              onChange={set("password")}
              autoComplete={isRegister ? "new-password" : "current-password"}
            />
            <button type="button" className="pw-toggle" onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
          </div>
          {isRegister && <small className="muted">At least 8 characters.</small>}
        </label>

        {error && <div className="alert error">{error}</div>}
        <button className="btn block" disabled={busy}>
          {busy ? <span className="spinner sm" /> : isRegister ? "Create account" : "Sign in"}
        </button>
        <p className="switch">
          {isRegister ? "Already have an account? " : "New here? "}
          <Link to={isRegister ? "/login" : "/register"}>{isRegister ? "Sign in" : "Create an account"}</Link>
        </p>
      </form>
    </div>
  );
}
