"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { AnalyticsDashboard, CaptionStudio, MediaLibrary, PublishingCalendar, type StudioAccount, type StudioContent, type StudioSchedule, type StudioSummary } from "./studio";

const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
type User = { id: string; email: string; full_name: string; role: string };
type Content = StudioContent;
type Schedule = StudioSchedule;
type Summary = StudioSummary;
type Discovery = { id: string; title: string; description: string; url: string; thumbnail_url?: string; channel: string };
type Caption = { caption: string; hashtags: string[]; title_suggestion: string; summary: string; mode: string };
type DraftClassification = { category: string; confidence: number; keywords: string[]; is_confident: boolean; alternatives: string[] };
type Account = StudioAccount;
type Notice = { id: string; title: string; message: string; kind: string; is_read: boolean; created_at: string };
type View = "Overview" | "Inspiration" | "Library" | "AI Studio" | "Calendar" | "Analytics" | "Settings" | "Admin";
const routeByView: Record<View, string> = {
  Overview: "/overview",
  Inspiration: "/inspiration",
  Library: "/library",
  "AI Studio": "/ai-studio",
  Calendar: "/calendar",
  Analytics: "/analytics",
  Settings: "/settings",
  Admin: "/admin",
};
const viewByRoute: Record<string, View> = {
  overview: "Overview",
  inspiration: "Inspiration",
  library: "Library",
  "ai-studio": "AI Studio",
  calendar: "Calendar",
  analytics: "Analytics",
  settings: "Settings",
  admin: "Admin",
};

const nav: { name: View; icon: string; group?: string }[] = [
  { name: "Overview", icon: "grid" }, { name: "Inspiration", icon: "spark", group: "CREATE" },
  { name: "Library", icon: "play" }, { name: "AI Studio", icon: "magic" },
  { name: "Calendar", icon: "calendar", group: "PUBLISH" }, { name: "Analytics", icon: "chart" },
  { name: "Settings", icon: "settings", group: "WORKSPACE" },
];

function Icon({ name, size = 16 }: { name: string; size?: number }) {
  const paths: Record<string, React.ReactNode> = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
    spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 16 .9 2.1L22 19l-2.1.9L19 22l-.9-2.1L16 19l2.1-.9L19 16Z"/></>,
    play: <><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m10 8 6 4-6 4V8Z"/></>,
    magic: <><path d="m15 4 5 5M4 20 16.5 7.5M7 7l.7 2.3L10 10l-2.3.7L7 13l-.7-2.3L4 10l2.3-.7L7 7Z"/><path d="m17 14 .7 2.3L20 17l-2.3.7L17 20l-.7-2.3L14 17l2.3-.7L17 14Z"/></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></>,
    chart: <><path d="M4 19V5M4 19h17"/><path d="m7 15 4-4 3 2 6-7"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.8 1.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2h-2.6v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-1.8-1.8.1-.1A1.7 1.7 0 0 0 8 15a1.7 1.7 0 0 0-1.5-1H6.3v-2.6h.2A1.7 1.7 0 0 0 8 10a1.7 1.7 0 0 0-.3-1.9l-.1-.1 1.8-1.8.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5v-.2H15v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1 1.8 1.8-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2v2.6h-.2a1.7 1.7 0 0 0-1.5 1Z"/></>,
    moon: <path d="M20.9 13A8.5 8.5 0 0 1 11 3.1 8.5 8.5 0 1 0 20.9 13Z"/>,
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4"/></>,
    plus: <><path d="M12 5v14M5 12h14"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4.5 4.5"/></>,
    arrow: <><path d="M5 12h14M13 6l6 6-6 6"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    upload: <><path d="M12 16V4m-4 4 4-4 4 4"/><path d="M4 16v4h16v-4"/></>,
    trend: <><path d="m4 15 5-5 4 3 7-8"/><path d="M15 5h5v5"/></>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
    copy: <><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.spark}</svg>;
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { ...init, headers: { ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...init?.headers } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

function Brand() {
  return <div className="brand"><div className="brand-mark">✳</div><div><div className="brand-name">ReelGenius AI</div><div className="brand-sub">Creator workspace</div></div></div>;
}

function NavItems({ current, onChange, isAdmin = false }: { current: View; onChange: (view: View) => void; isAdmin?: boolean }) {
  const items = isAdmin ? [...nav, { name: "Admin" as View, icon: "settings", group: "ADMIN" }] : nav;
  return <>{items.map((item) => <div key={item.name}>{item.group && <div className="nav-label nav-group-label">{item.group}</div>}<button className={"nav-item " + (current === item.name ? "active" : "")} aria-current={current === item.name ? "page" : undefined} onClick={() => onChange(item.name)}><span className="nav-icon"><Icon name={item.icon} /></span>{item.name}{item.name === "AI Studio" && <span className="nav-badge">AI</span>}</button></div>)}</>;
}

function AuthScreen({ onAuth, onToast }: { onAuth: (token: string, user: User) => void; onToast: (message: string) => void }) {
  const [mode, setMode] = useState<"login" | "register" | "forgot">("register");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      if (mode === "forgot") {
        const result = await request<{ message: string }>("/auth/forgot-password", "", { method: "POST", body: JSON.stringify({ email }) });
        onToast(result.message); setMode("login");
      } else {
        const result = await request<{ access_token: string; user: User }>(`/auth/${mode === "register" ? "register" : "login"}`, "", { method: "POST", body: JSON.stringify(mode === "register" ? { email, full_name: name, password } : { email, password }) });
        onAuth(result.access_token, result.user); onToast(mode === "register" ? "Your creator workspace is ready" : "Welcome back");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Could not sign in"); }
    finally { setBusy(false); }
  };
  const googleLogin = async () => {
    try { const url = await request<{ authorization_url: string }>("/auth/google/login-url", ""); window.location.href = url.authorization_url; }
    catch (e) { setError(e instanceof Error ? e.message : "Google sign in is unavailable"); }
  };
  const title = mode === "register" ? "Create your workspace" : mode === "forgot" ? "Reset your password" : "Welcome back";
  const subtitle = mode === "register" ? "Start organizing your next great idea." : mode === "forgot" ? "We’ll email a secure reset link if the account exists." : "Sign in to pick up where you left off.";
  return <main className="auth-screen"><div className="auth-grid"><section className="auth-story"><Brand /><div className="eyebrow" style={{ marginTop: 42 }}>A calmer way to create</div><h1>Make every idea <span style={{ color: "#557562" }}>go further.</span></h1><p>Discover what inspires you, shape it into your own story, and keep your publishing rhythm in one thoughtful workspace.</p></section><section className="auth-card"><h2>{title}</h2><p>{subtitle}</p><form onSubmit={submit}>{mode === "register" && <div className="field"><label htmlFor="name">Your name</label><input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} placeholder="Alex Morgan" /></div>}<div className="field"><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@studio.com" /></div>{mode !== "forgot" && <div className="field"><label htmlFor="password">Password</label><input id="password" type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} required minLength={mode === "register" ? 10 : 1} placeholder={mode === "register" ? "At least 10 characters" : "Your password"} /></div>}<button className="primary-button" type="submit" disabled={busy} style={{ marginTop: 18, width: "100%" }}>{busy ? "One moment…" : mode === "register" ? "Create workspace" : mode === "forgot" ? "Send reset link" : "Sign in"}<Icon name="arrow" /></button></form>{mode !== "forgot" && <button className="secondary-button" onClick={googleLogin} style={{ marginTop: 9, width: "100%" }}>Continue with Google</button>}{error && <div className="notice">{error}</div>}{mode === "login" && <p style={{ marginTop: 13, textAlign: "center" }}><button className="auth-toggle" onClick={() => { setMode("forgot"); setError(""); }}>Forgot password?</button></p>}<p style={{ marginTop: 19, textAlign: "center" }}>{mode === "register" ? "Already have an account? " : "New to ReelGenius? "}<button className="auth-toggle" onClick={() => { setMode(mode === "register" ? "login" : "register"); setError(""); }}>{mode === "register" ? "Sign in" : "Create an account"}</button></p><div className="field-hint" style={{ marginTop: 18, textAlign: "center" }}>Your uploads and linked accounts stay under your control.</div></section></div></main>;
}

function StatCard({ title, value, caption, icon, color }: { title: string; value: string | number; caption: string; icon: string; color: string }) {
  return <article className="card stat-card"><div className="stat-top">{title}<span className={`stat-icon ${color}`}><Icon name={icon} size={15} /></span></div><div className="stat-number">{value}</div><div className="stat-foot">{caption}</div></article>;
}

function Overview({ summary, content, schedules, weekly, onNavigate }: { summary: Summary; content: Content[]; schedules: Schedule[]; weekly: { date: string; views: number; likes: number }[]; onNavigate: (view: View) => void }) {
  const total = weekly.reduce((sum, day) => sum + day.views, 0);
  const max = Math.max(1, ...weekly.map((day) => day.views));
  const points = weekly.map((day, index) => `${25 + index * (490 / Math.max(weekly.length - 1, 1))},${150 - (day.views / max) * 118}`).join(" ");
  const d = weekly.length ? `M ${points}` : "";
  const fill = weekly.length ? `${d} L 515,155 L 25,155 Z` : "";
  return <><div className="welcome-row"><div><div className="eyebrow">Your creator overview</div><h1>Make room for <span style={{ color: "#66806c" }}>good ideas.</span></h1><div className="welcome-copy">Here’s what’s moving in your content workspace today.</div></div><div className="date-chip"><Icon name="calendar" size={14} />{new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date())}</div></div><div className="stats-grid"><StatCard title="Content managed" value={summary.content_managed} caption="Across your library" icon="play" color="green" /><StatCard title="Posts published" value={summary.published} caption="Sent from your workspace" icon="trend" color="lilac" /><StatCard title="In the queue" value={summary.scheduled} caption={`${summary.failed} need attention`} icon="clock" color="orange" /><StatCard title="Views tracked" value={summary.views.toLocaleString()} caption="From connected insights" icon="chart" color="blue" /></div><div className="content-grid"><section className="card panel"><div className="panel-heading"><div><div className="panel-title">Audience at a glance</div><div className="panel-subtitle">Views and engagement from authorized account data</div></div><span className="nav-badge" style={{ padding: "7px 10px" }}>Last 7 days</span></div><div className="chart-value">{total.toLocaleString()} <span style={{ color: "#929b95", fontSize: 11, fontWeight: 450 }}>views this week</span></div><div className="chart-caption">Data reported by your connected social accounts</div><div className="chart-area"><svg viewBox="0 0 540 180" preserveAspectRatio="none" role="img" aria-label="Weekly views chart"><defs><linearGradient id="chartGradient" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#89aa98" stopOpacity=".24"/><stop offset="1" stopColor="#89aa98" stopOpacity="0"/></linearGradient></defs>{[25,65,105,145].map((y) => <line key={y} x1="25" x2="515" y1={y} y2={y} className="chart-gridline" />)}{weekly.length > 1 && <><path d={fill} className="chart-fill"/><path d={d} className="chart-line"/>{weekly.map((point, i) => <circle key={point.date} cx={25 + i * (490 / Math.max(weekly.length - 1, 1))} cy={150 - (point.views / max) * 118} r="3.2" fill="#557969" />)}</>}{weekly.filter((_, i) => i % Math.max(1, Math.ceil(weekly.length / 7)) === 0).map((point, i) => <text key={point.date} x={25 + i * (490 / Math.max(Math.ceil(weekly.length / Math.max(1, Math.ceil(weekly.length / 7))) - 1, 1))} y="174" className="chart-label">{new Date(`${point.date}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" })}</text>)}</svg>{total === 0 && <div className="chart-empty">Connect an account to see your audience data</div>}</div><div className="source-note">Metrics are only shown when supplied by an authorized platform connection.</div></section><section className="card panel"><div className="panel-heading"><div><div className="panel-title">Coming up</div><div className="panel-subtitle">Your next moments to publish</div></div><button className="auth-toggle" onClick={() => onNavigate("Calendar")}>See calendar →</button></div><div className="activity-list">{schedules.filter((item) => item.status === "scheduled").slice(0, 3).map((item) => <div className="activity-item" key={item.id}><div className="activity-marker"><Icon name="clock" size={14} /></div><div style={{ minWidth: 0 }}><div className="activity-title">{item.content_title}</div><div className="activity-meta">{new Date(item.publish_at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</div></div><span className="activity-status">{item.approved ? "Ready" : "Review"}</span></div>)}{!schedules.length && <div className="empty-state" style={{ padding: 20 }}>Your calendar is clear. Plan a post when you’re ready.</div>}</div></section></div><div className="lower-grid"><section className="card panel"><div className="panel-heading"><div><div className="panel-title">Recently added</div><div className="panel-subtitle">A little momentum from your library</div></div><button className="auth-toggle" onClick={() => onNavigate("Library")}>View library →</button></div><div>{content.slice(0, 4).map((item) => <div className="content-row" key={item.id}><div className="thumb">{item.thumbnail_url && item.origin !== "upload" ? <img src={item.thumbnail_url} alt="" /> : <Icon name="play" />}</div><div style={{ minWidth: 0 }}><div className="content-name">{item.title}</div><div className="content-meta">{item.origin === "discovery" ? "Inspiration" : "Your video"} · {new Date(item.created_at).toLocaleDateString()}</div></div><span className="content-state">{item.status}</span></div>)}{!content.length && <div className="empty-state" style={{ marginTop: 14 }}>Save inspiration or upload your first video to get started.</div>}</div></section><section className="card ideas-card"><div className="idea-spark">✳</div><div className="idea-kicker">A small creative nudge</div><div className="idea-heading">Your next post can start with one good question.</div><p className="idea-copy">Try “What surprised me while making this?” and let your behind-the-scenes footage tell the rest.</p><button className="idea-button" onClick={() => onNavigate("AI Studio")}>Open AI Studio <span style={{ marginLeft: 6 }}>↗</span></button></section></div></>;
}

function IdeasAndClassification({ token }: { token: string }) {
  const [topic, setTopic] = useState("");
  const [ideas, setIdeas] = useState<string[]>([]);
  const [ideaBusy, setIdeaBusy] = useState(false);
  const [ideaError, setIdeaError] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<DraftClassification | null>(null);
  const [classifyBusy, setClassifyBusy] = useState(false);
  const [classifyError, setClassifyError] = useState("");

  const brainstorm = async (event: FormEvent) => {
    event.preventDefault();
    const cleanTopic = topic.trim();
    setIdeaError("");
    if (cleanTopic.length < 2 || cleanTopic.length > 180) {
      setIdeas([]);
      setIdeaError("Enter a topic between 2 and 180 characters.");
      return;
    }
    setIdeaBusy(true);
    try {
      const result = await request<{ ideas: string[] }>("/ai/ideas", token, {
        method: "POST",
        body: JSON.stringify({ topic: cleanTopic, platform: "instagram", language: "en" }),
      });
      setIdeas(result.ideas);
    } catch (error) {
      setIdeaError(error instanceof Error ? error.message : "Could not create ideas. Try again.");
    } finally {
      setIdeaBusy(false);
    }
  };

  const classify = async (event: FormEvent) => {
    event.preventDefault();
    const cleanTitle = title.trim();
    const cleanDescription = description.trim();
    setClassifyError("");
    setCategory(null);
    if (!cleanTitle || cleanTitle.length > 240 || cleanDescription.length > 5000) {
      setClassifyError("Enter a title up to 240 characters and a description up to 5,000 characters.");
      return;
    }
    setClassifyBusy(true);
    try {
      setCategory(await request<DraftClassification>("/ai/classify", token, {
        method: "POST",
        body: JSON.stringify({ title: cleanTitle, description: cleanDescription || null }),
      }));
    } catch (error) {
      setClassifyError(error instanceof Error ? error.message : "Could not classify this draft. Try again.");
    } finally {
      setClassifyBusy(false);
    }
  };

  return <div className="tool-layout" style={{ marginTop: 15 }}>
    <section className="card tool-panel">
      <div className="panel-title">Brainstorm a few ideas</div>
      <div className="panel-subtitle">Original short-form concepts, shaped around your topic.</div>
      <form onSubmit={brainstorm}>
        <div className="field">
          <label htmlFor="idea-topic">Topic or theme</label>
          <input id="idea-topic" value={topic} onChange={(event) => setTopic(event.target.value)} required minLength={2} maxLength={180} placeholder="Slow mornings, small business, trail running…" />
        </div>
        <button className="secondary-button" disabled={ideaBusy} style={{ marginTop: 12 }}>{ideaBusy ? "Thinking…" : "Suggest ideas"}</button>
      </form>
      {ideaError && <div className="notice" role="alert">{ideaError}</div>}
      {ideas.length > 0 && <ol style={{ color: "#59655e", fontSize: 11, lineHeight: 1.7, paddingLeft: 20 }}>{ideas.map((idea) => <li key={idea} style={{ marginTop: 8 }}>{idea}</li>)}</ol>}
    </section>
    <section className="card tool-panel">
      <div className="panel-title">Classify a draft</div>
      <div className="panel-subtitle">A quick topic signal to help organize your library.</div>
      <form onSubmit={classify}>
        <div className="field">
          <label htmlFor="classify-title">Title</label>
          <input id="classify-title" value={title} onChange={(event) => setTitle(event.target.value)} required maxLength={240} placeholder="A simple guide to weekend hiking" />
        </div>
        <div className="field">
          <label htmlFor="classify-description">Description</label>
          <textarea id="classify-description" value={description} onChange={(event) => setDescription(event.target.value)} maxLength={5000} placeholder="Optional context" />
        </div>
        <button className="secondary-button" disabled={classifyBusy} style={{ marginTop: 12 }}>{classifyBusy ? "Analyzing…" : "Suggest a category"}</button>
      </form>
      {classifyError && <div className="notice" role="alert">{classifyError}</div>}
      {category && <div className={`result-box${category.is_confident ? "" : " low-confidence-result"}`} style={{ marginTop: 14 }} role="status" aria-live="polite">
        {category.is_confident
          ? <><b>{category.category}</b> · {Math.round(category.confidence * 100)}% confidence</>
          : <><b>{category.category === "Unclear" ? "No clear match" : "Possible match: " + category.category}</b> · {Math.round(category.confidence * 100)}% confidence · review suggested</>}
        {!category.is_confident && category.alternatives.length > 0 && <>
          <div className="field-hint" style={{ marginTop: 7 }}>Other categories to consider</div>
          <div className="tag-list">{category.alternatives.map((alternative) => <span className="tag" key={alternative}>{alternative}</span>)}</div>
        </>}
        {category.keywords.length > 0 && <div className="field-hint" style={{ marginTop: 7 }}>Signals: {category.keywords.join(", ")}</div>}
      </div>}
    </section>
  </div>;
}


function Discovery({ token, onSaved, onToast }: { token: string; onSaved: () => void; onToast: (message: string) => void }) {
  const [query, setQuery] = useState(""); const [items, setItems] = useState<Discovery[]>([]); const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  const search = async (event: FormEvent) => { event.preventDefault(); setBusy(true); setError(""); try { setItems(await request<Discovery[]>(`/discovery/youtube?q=${encodeURIComponent(query)}`, token)); } catch (e) { setError(e instanceof Error ? e.message : "Search failed"); } finally { setBusy(false); } };
  const save = async (item: Discovery) => { try { await request("/content", token, { method: "POST", body: JSON.stringify({ title: item.title, source_url: item.url, description: item.description }) }); onSaved(); onToast("Saved to your inspiration library"); } catch (e) { onToast(e instanceof Error ? e.message : "Could not save this result"); } };
  return <><div className="section-heading"><div><div className="eyebrow">Find your next spark</div><h1>Inspiration</h1></div></div><section className="card panel"><div className="panel-title">Search public YouTube videos</div><div className="panel-subtitle">Save references for ideas. Discovery videos are never copied or published by ReelGenius.</div><form className="toolbar" onSubmit={search}><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Try “slow living”, “travel film”…" minLength={2} required /><button className="primary-button" disabled={busy}><Icon name="search" />{busy ? "Searching…" : "Search"}</button></form>{error && <div className="notice">{error}</div>}{items.length > 0 ? <div className="cards-grid">{items.map((item) => <article className="card search-card" key={item.id}><div className="search-image">{item.thumbnail_url && <img src={item.thumbnail_url} alt="" />}</div><div className="search-body"><div className="media-title">{item.title}</div><p>{item.channel} · {item.description.slice(0, 95)}{item.description.length > 95 ? "…" : ""}</p><button className="auth-toggle" onClick={() => save(item)}>Save reference +</button></div></article>)}</div> : !busy && <div className="empty-state">Search by a topic or format. Results come from YouTube’s authorized Data API or a clearly labeled local sample feed.</div>}</section></>;
}

function SettingsView({ token, user, accounts, onRefresh, onUser, onToast }: { token: string; user: User; accounts: Account[]; onRefresh: () => void; onUser: (user: User) => void; onToast: (message: string) => void }) {
  const [error, setError] = useState("");
  const [profileName, setProfileName] = useState(user.full_name);
  const [profileEmail, setProfileEmail] = useState(user.email);
  const [currentPassword, setCurrentPassword] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);
  useEffect(() => { const params = new URLSearchParams(window.location.search); if (params.get("instagram") === "connected") { onRefresh(); onToast("Instagram account connected"); window.history.replaceState({}, "", window.location.pathname); } // Read once after the OAuth redirect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const connect = async () => { setError(""); try { const result = await request<{ authorization_url: string }>("/social/instagram/authorize-url", token); window.location.href = result.authorization_url; } catch (e) { setError(e instanceof Error ? e.message : "Instagram connection is unavailable"); } };
  const remove = async (account: Account) => { try { await request(`/social/accounts/${account.id}`, token, { method: "DELETE" }); onRefresh(); onToast("Account disconnected"); } catch (e) { onToast(e instanceof Error ? e.message : "Could not disconnect account"); } };
  const addDemo = async () => { try { await request("/social/accounts/demo", token, { method: "POST" }); onRefresh(); onToast("Local demo channel connected"); } catch (e) { onToast(e instanceof Error ? e.message : "Demo channel unavailable"); } };
  const saveProfile = async (event: FormEvent) => { event.preventDefault(); setProfileBusy(true); setError(""); const payload: Record<string, string> = { full_name: profileName }; if (profileEmail.toLowerCase() !== user.email.toLowerCase()) { payload.email = profileEmail; payload.current_password = currentPassword; } try { const saved = await request<User>("/auth/me", token, { method: "PATCH", body: JSON.stringify(payload) }); onUser(saved); setCurrentPassword(""); onToast("Profile updated"); } catch (e) { setError(e instanceof Error ? e.message : "Could not update profile"); } finally { setProfileBusy(false); } };
  return <><div className="section-heading"><div><div className="eyebrow">Your controls</div><h1>Workspace settings</h1></div></div><div className="tool-layout"><section className="card tool-panel"><div className="panel-title">Your profile</div><div className="panel-subtitle">Update your account name and email.</div><form onSubmit={saveProfile}><div className="field"><label htmlFor="profile-name">Full name</label><input id="profile-name" value={profileName} minLength={2} maxLength={120} required onChange={(e) => setProfileName(e.target.value)} /></div><div className="field"><label htmlFor="profile-email">Email address</label><input id="profile-email" type="email" value={profileEmail} required onChange={(e) => setProfileEmail(e.target.value)} /></div>{profileEmail.toLowerCase() !== user.email.toLowerCase() && <div className="field"><label htmlFor="current-password">Current password to confirm email change</label><input id="current-password" type="password" autoComplete="current-password" value={currentPassword} required onChange={(e) => setCurrentPassword(e.target.value)} /></div>}<button className="secondary-button" type="submit" disabled={profileBusy} style={{ marginTop: 13 }}>{profileBusy ? "Saving…" : "Save profile"}</button></form><div className="panel-title" style={{ marginTop: 27 }}>Connected channels</div><div className="panel-subtitle">Connect only accounts you own or are authorized to manage.</div><div className="activity-list">{accounts.map((account) => <div className="activity-item" key={account.id}><div className="activity-marker">◎</div><div style={{ flex: 1 }}><div className="activity-title">{account.display_name}</div><div className="activity-meta">Instagram · {account.display_name.startsWith("Local") ? "mock publishing only" : account.is_eligible ? "API publishing eligible" : "connected · manual publishing only"}</div></div><button className="auth-toggle" onClick={() => remove(account)}>Disconnect</button></div>)}{!accounts.length && <div className="empty-state" style={{ marginTop: 14 }}>No channels connected. You can still build a calendar and approve posts manually.</div>}</div><button className="primary-button" onClick={connect} style={{ marginTop: 16 }}>Connect Instagram <Icon name="arrow" /></button><button className="secondary-button" onClick={addDemo} style={{ marginLeft: 7, marginTop: 16 }}>Add local demo channel</button>{error && <div className="notice">{error}</div>}<div className="field-hint" style={{ marginTop: 10 }}>Instagram API publishing depends on account eligibility, app review and the permissions available to your Meta app. The local demo channel never sends posts externally.</div></section><section className="card tool-panel"><div className="panel-title">Privacy and content rights</div><div className="panel-subtitle">A few important defaults for a safer creator workflow.</div><div className="activity-list"><div className="activity-item"><div className="activity-marker"><Icon name="check" size={14} /></div><div><div className="activity-title">Your videos stay private</div><div className="activity-meta">Uploads are served using short-lived signed links and are not shared to discovery.</div></div></div><div className="activity-item"><div className="activity-marker"><Icon name="check" size={14} /></div><div><div className="activity-title">Inspiration is a reference</div><div className="activity-meta">Saved YouTube links cannot be scheduled or copied into a post.</div></div></div><div className="activity-item"><div className="activity-marker"><Icon name="check" size={14} /></div><div><div className="activity-title">Approval before publishing</div><div className="activity-meta">Each scheduled post starts in a review state.</div></div></div></div></section></div></>;
}

function AdminView({ token }: { token: string }) {
  const [data, setData] = useState<{ users: number; jobs: Record<string, number> } | null>(null);
  const [jobs, setJobs] = useState<{ id: string; status: string; attempts: number; last_error?: string }[]>([]);
  const [users, setUsers] = useState<{ id: string; email: string; full_name: string; role: string; is_active: boolean }[]>([]);
  const [providers, setProviders] = useState<Record<string, boolean> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { void Promise.all([request<typeof data>("/admin/overview", token), request<typeof jobs>("/admin/jobs", token), request<typeof users>("/admin/users", token), request<{ providers: Record<string, boolean> }>("/admin/config", token)]).then(([overview, recentJobs, recentUsers, config]) => { setData(overview); setJobs(recentJobs || []); setUsers(recentUsers || []); setProviders(config.providers); }).catch((e) => setError(e instanceof Error ? e.message : "Admin data is unavailable")); }, [token]);
  const updateUser = async (entry: (typeof users)[number], patch: { role?: string; is_active?: boolean }) => { try { const changed = await request<(typeof users)[number]>(`/admin/users/${entry.id}`, token, { method: "PATCH", body: JSON.stringify(patch) }); setUsers(users.map((user) => user.id === entry.id ? changed : user)); } catch (e) { setError(e instanceof Error ? e.message : "Could not update account"); } };
  return <><div className="section-heading"><div><div className="eyebrow">Workspace operations</div><h1>Admin dashboard</h1></div></div>{error ? <div className="notice">{error}</div> : <><div className="stats-grid"><StatCard title="Registered users" value={data?.users ?? "—"} caption="Creator workspaces" icon="grid" color="green" />{Object.entries(data?.jobs || {}).slice(0, 3).map(([status, count]) => <StatCard key={status} title={`${status} jobs`} value={count} caption="Publishing worker status" icon="clock" color="lilac" />)}</div><section className="card panel" style={{ marginBottom: 15 }}><div className="panel-heading"><div><div className="panel-title">Platform connections</div><div className="panel-subtitle">Configured status only · secret values are never shown</div></div><span className="status-pill scheduled">{data?.jobs ? "API online" : "Checking"}</span></div><div className="tag-list">{Object.entries(providers || {}).map(([name, ready]) => <span className="tag" key={name}>{name.replace("_", " ")}: {ready ? "connected" : "not configured"}</span>)}</div></section><section className="card panel" style={{ marginBottom: 15 }}><div className="panel-title">Recent publishing jobs</div><div className="table-wrap"><table className="data-table"><thead><tr><th>Job</th><th>Status</th><th>Attempts</th><th>Last error</th></tr></thead><tbody>{jobs.map((job) => <tr key={job.id}><td>{job.id.slice(0, 8)}</td><td><span className={`status-pill ${job.status}`}>{job.status}</span></td><td>{job.attempts}</td><td>{job.last_error || "—"}</td></tr>)}</tbody></table>{!jobs.length && <div className="empty-state" style={{ marginTop: 12 }}>No publishing jobs yet.</div>}</div></section><section className="card panel"><div className="panel-title">Creator accounts</div><div className="table-wrap"><table className="data-table"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>State</th><th>Actions</th></tr></thead><tbody>{users.map((entry) => <tr key={entry.id}><td>{entry.full_name}</td><td>{entry.email}</td><td>{entry.role}</td><td>{entry.is_active ? "Active" : "Disabled"}</td><td><button className="auth-toggle" onClick={() => void updateUser(entry, { is_active: !entry.is_active })}>{entry.is_active ? "Disable" : "Enable"}</button><span style={{ color: "#ccd1cc", padding: "0 5px" }}>·</span><button className="auth-toggle" onClick={() => void updateUser(entry, { role: entry.role === "admin" ? "creator" : "admin" })}>{entry.role === "admin" ? "Remove admin" : "Make admin"}</button></td></tr>)}</tbody></table></div></section></>}</>;
}

export default function Home() {
  const router = useRouter();
  const pathname = usePathname();
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [view, setView] = useState<View>("Overview");
  const [summary, setSummary] = useState<Summary>({ content_managed: 0, scheduled: 0, published: 0, failed: 0, views: 0, likes: 0, comments: 0, shares: 0 });
  const [content, setContent] = useState<Content[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [weekly, setWeekly] = useState<{ date: string; views: number; likes: number; comments: number }[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [toast, setToast] = useState("");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  const menuButton = useRef<HTMLButtonElement>(null);
  const showToast = useCallback((message: string) => { setToast(message); window.setTimeout(() => setToast(""), 3500); }, []);
  const refresh = useCallback(async (activeToken = token) => {
    if (!activeToken) return;
    setLoading(true);
    try {
      const [me, stats, library, calendar, channels, chart, notifications] = await Promise.all([
        request<User>("/auth/me", activeToken), request<Summary>("/dashboard/summary", activeToken),
        request<Content[]>("/content", activeToken), request<Schedule[]>("/publishing/schedules", activeToken),
        request<Account[]>("/social/accounts", activeToken), request<{ date: string; views: number; likes: number; comments: number }[]>("/analytics/weekly", activeToken),
        request<Notice[]>("/notifications", activeToken),
      ]);
      setUser(me); setSummary(stats); setContent(library); setSchedules(calendar); setAccounts(channels); setWeekly(chart); setNotices(notifications);
    } catch (cause) {
      if (cause instanceof Error && /token|authorized/i.test(cause.message)) {
        localStorage.removeItem("reelgenius_token"); setToken(""); setUser(null);
      } else showToast(cause instanceof Error ? cause.message : "Could not refresh workspace");
    } finally { setLoading(false); }
  }, [token, showToast]);
  useEffect(() => {
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const oauthToken = hash.get("token");
    const stored = oauthToken || localStorage.getItem("reelgenius_token") || "";
    const storedTheme = localStorage.getItem("reelgenius_theme");
    if (storedTheme === "dark" || storedTheme === "light") setTheme(storedTheme);
    if (oauthToken) { localStorage.setItem("reelgenius_token", oauthToken); window.history.replaceState({}, "", window.location.pathname); }
    if (stored) setToken(stored);
  }, []);
  useEffect(() => { if (token) void refresh(token); }, [token, refresh]);
  useEffect(() => {
    const route = pathname.split("/").filter(Boolean)[0] || "overview";
    setView(viewByRoute[route] || "Overview");
  }, [pathname]);
  useEffect(() => {
    if (!mobileMenu) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setMobileMenu(false); menuButton.current?.focus(); }
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileMenu]);
  const onAuth = (newToken: string, nextUser: User) => { localStorage.setItem("reelgenius_token", newToken); setToken(newToken); setUser(nextUser); };
  const signOut = () => { localStorage.removeItem("reelgenius_token"); setToken(""); setUser(null); setView("Overview"); setMobileMenu(false); };
  const activeLabel = useMemo(() => view, [view]);
  const userInitials = (user?.full_name || "Creator").split(" ").map((part) => part[0]).join("").slice(0, 2).toUpperCase();
  if (!token || !user) return <><AuthScreen onAuth={onAuth} onToast={showToast} />{toast && <div className="toast" role="status">{toast}</div>}</>;
  const navTo = (next: View) => { setView(next); setMobileMenu(false); setNotificationOpen(false); router.push(routeByView[next]); };
  const toggleTheme = () => { const next = theme === "light" ? "dark" : "light"; localStorage.setItem("reelgenius_theme", next); setTheme(next); };
  const markRead = async (notice: Notice) => {
    if (notice.is_read) return;
    try {
      await request("/notifications/" + notice.id + "/read", token, { method: "POST" });
      setNotices((current) => current.map((item) => item.id === notice.id ? { ...item, is_read: true } : item));
    } catch (cause) { showToast(cause instanceof Error ? cause.message : "Could not mark notification as read"); }
  };
  const unreadCount = notices.filter((item) => !item.is_read).length;
  const brand = <Brand />;
  const navigation = <nav className="nav-list" aria-label="Main navigation"><NavItems current={view} onChange={navTo} isAdmin={user.role === "admin"} /></nav>;
  const accountFooter = <div className="sidebar-bottom"><div className="plan-card"><div className="plan-row"><div className="plan-title">Studio plan</div><span className="plan-pill">FREE</span></div><div className="plan-copy">A tidy home for your ideas, drafts and publishing rhythm.</div><div className="plan-track"><div className="plan-fill" /></div></div><button className="profile-row" onClick={signOut} aria-label={"Sign out " + user.full_name}><span className="avatar">{userInitials}</span><span className="profile-copy"><span className="profile-name">{user.full_name}</span><span className="profile-email">{user.email} &#183; Sign out</span></span><span className="signout-mark" aria-hidden="true">&#8599;</span></button></div>;
  return <div className="app-shell" data-theme={theme}>
    <aside className="sidebar">{brand}{navigation}{accountFooter}</aside>
    {mobileMenu && <><button className="drawer-backdrop" type="button" aria-label="Close navigation" onClick={() => { setMobileMenu(false); menuButton.current?.focus(); }} /><aside className="mobile-drawer" aria-label="Navigation drawer">{brand}<button className="drawer-close icon-button" type="button" aria-label="Close navigation" onClick={() => { setMobileMenu(false); menuButton.current?.focus(); }}>&#215;</button>{navigation}{accountFooter}</aside></>}
    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button ref={menuButton} className="mobile-menu" onClick={() => setMobileMenu((open) => !open)} aria-label={mobileMenu ? "Close navigation" : "Open navigation"} aria-expanded={mobileMenu}><Icon name="menu" /></button><span className="topbar-brand">ReelGenius <span>/ {activeLabel}</span></span></div>
        <div className="top-actions"><button className="icon-button" aria-label={"Switch to " + (theme === "light" ? "dark" : "light") + " mode"} title={(theme === "light" ? "Dark" : "Light") + " mode"} onClick={toggleTheme}><Icon name={theme === "light" ? "moon" : "sun"} size={15} /></button>
          <div className="notification-wrap"><button className="icon-button notification-trigger" aria-label={unreadCount ? "Notifications, " + unreadCount + " unread" : "Notifications"} aria-expanded={notificationOpen} onClick={() => setNotificationOpen((open) => !open)}><Icon name="bell" size={15} />{unreadCount > 0 && <span className="notify-dot" />}</button>{notificationOpen && <section className="notification-popover" aria-label="Notifications"><div className="panel-heading"><div><strong className="panel-title">Notifications</strong><p className="panel-subtitle">Recent workspace updates</p></div><button className="text-button" type="button" onClick={() => setNotificationOpen(false)}>Close</button></div>{notices.length ? notices.slice(0, 8).map((notice) => <button type="button" className={"notification-item" + (notice.is_read ? " is-read" : "")} key={notice.id} onClick={() => void markRead(notice)}><span className="notification-dot" /><span><strong>{notice.title}</strong><small>{notice.message}</small><time dateTime={notice.created_at}>{new Date(notice.created_at).toLocaleString()}</time></span></button>) : <div className="empty-inline">You&apos;re all caught up.</div>}</section>}</div>
          <button className="create-button" onClick={() => navTo("AI Studio")}><Icon name="plus" size={14} />Create something</button>
        </div>
      </header>
      <div className="page-content">{loading && <div className="refresh-indicator" role="status"><span className="loading-dot" />Refreshing your workspace</div>}
        {view === "Overview" && <Overview summary={summary} content={content} schedules={schedules} weekly={weekly} onNavigate={navTo} />}
        {view === "AI Studio" && <><CaptionStudio token={token} onToast={showToast} onSaved={() => void refresh()} /><IdeasAndClassification token={token} /></>}
        {view === "Inspiration" && <Discovery token={token} onSaved={() => void refresh()} onToast={showToast} />}
        {view === "Library" && <MediaLibrary token={token} content={content} onRefresh={() => void refresh()} onToast={showToast} />}
        {view === "Calendar" && <PublishingCalendar token={token} content={content} schedules={schedules} accounts={accounts} onRefresh={() => void refresh()} onToast={showToast} />}
        {view === "Analytics" && <AnalyticsDashboard token={token} summary={summary} weekly={weekly} accounts={accounts} />}
        {view === "Settings" && <SettingsView token={token} user={user} accounts={accounts} onRefresh={() => void refresh()} onUser={setUser} onToast={showToast} />}
        {view === "Admin" && user.role === "admin" && <AdminView token={token} />}
      </div>
    </main>
    {toast && <div className="toast" role="status">{toast}</div>}
  </div>;
}
