"use client";

import { FormEvent, useEffect, useState } from "react";

const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  useEffect(() => setToken(new URLSearchParams(window.location.search).get("token") || ""), []);
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch(`${API}/auth/reset-password`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "This reset link is invalid or expired.");
      setDone(true);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not reset password"); }
    finally { setBusy(false); }
  };
  return <main className="auth-screen"><section className="auth-card" style={{ maxWidth: 400, width: "100%" }}><div className="brand" style={{ padding: "0 0 24px" }}><div className="brand-mark">✳</div><div><div className="brand-name">ReelGenius AI</div><div className="brand-sub">Creator workspace</div></div></div><h2>{done ? "Password updated" : "Choose a new password"}</h2><p>{done ? "Your account is ready. Sign in with your new password." : "Use at least 10 characters for your new password."}</p>{done ? <a className="primary-button" href="/" style={{ marginTop: 14, textDecoration: "none", width: "100%" }}>Back to sign in</a> : <form onSubmit={submit}><div className="field"><label htmlFor="new-password">New password</label><input id="new-password" autoComplete="new-password" type="password" minLength={10} maxLength={128} required value={password} onChange={(e) => setPassword(e.target.value)} /></div><button className="primary-button" disabled={busy || !token} style={{ marginTop: 17, width: "100%" }}>{busy ? "Updating…" : "Update password"}</button>{!token && <div className="notice">This link is missing its reset token. Request a new password reset from the sign in page.</div>}{error && <div className="notice">{error}</div>}</form>}</section></main>;
}
