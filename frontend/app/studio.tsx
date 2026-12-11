"use client";

import { ChangeEvent, DragEvent, FormEvent, useEffect, useMemo, useRef, useState } from "react";

const API = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
const MAX_UPLOAD_BYTES = 500 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".m4v", ".webm"];
const ACCEPTED_MIME_TYPES = ["video/mp4", "video/quicktime", "video/x-m4v", "video/webm", "application/octet-stream"];

export type CaptionPlatform = "instagram" | "youtube" | "tiktok" | "linkedin" | "general";
export type StudioContent = {
  id: string;
  title: string;
  source_url?: string | null;
  thumbnail_url?: string | null;
  media_url?: string | null;
  media_type?: string;
  origin: "upload" | "discovery" | "manual";
  status: string;
  description?: string | null;
  created_at: string;
  category_id?: string | null;
};
export type StudioSchedule = {
  id: string;
  content_id: string;
  content_title: string;
  content_origin?: StudioContent["origin"];
  media_url?: string | null;
  social_account_id?: string | null;
  publish_at: string;
  caption: string;
  approval_required: boolean;
  approved: boolean;
  status: "scheduled" | "processing" | "published" | "failed" | "cancelled";
  last_error?: string | null;
  is_owner?: boolean;
};
type ScheduleCollaborator = { id: string; user_id: string; email: string; full_name: string; created_at: string };
export type StudioAccount = { id: string; platform: "instagram"; display_name: string; is_eligible: boolean };
export type StudioSummary = {
  content_managed: number;
  scheduled: number;
  published: number;
  failed: number;
  views: number;
  likes: number;
  comments: number;
  shares: number;
};
type CaptionResult = {
  caption: string;
  hashtags: string[];
  title_suggestion: string;
  summary: string;
  language: string;
  mode: "live" | "mock";
};
type BestTimes = {
  status: "ready" | "insufficient_data";
  sample_posts: number;
  recommendations: { weekday: string; hour_utc: number; average_engagement_rate: number; sample_posts: number }[];
};
type WeeklyPoint = { date: string; views: number; likes: number; comments: number };
type PostMetric = {
  id?: string;
  content_id?: string | null;
  social_account_id?: string | null;
  platform: "instagram" | "youtube" | "tiktok" | "linkedin" | "facebook" | null;
  captured_at: string;
  title: string;
  views: number;
  likes: number;
  comments: number;
  shares: number;
  engagement_rate: number;
};
type ReviewComment = {
  id: string;
  schedule_id: string;
  parent_id: string | null;
  user_id: string;
  author_name: string;
  body: string;
  created_at: string;
};
type NoticeProps = { message: string; onRetry?: () => void };

async function apiRequest<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const isForm = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const response = await fetch(API + path, {
    ...init,
    headers: {
      ...(!isForm ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => ({}));
    let detail: unknown = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : null;
    if (Array.isArray(detail)) detail = detail.map((item) => item && typeof item === "object" && "msg" in item ? String((item as { msg: unknown }).msg) : String(item)).join("; ");
    throw new Error(typeof detail === "string" ? detail : "Request failed (" + response.status + ")");
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function InlineError({ message, onRetry }: NoticeProps) {
  return <div className="notice" role="alert"><span>{message}</span>{onRetry && <button className="text-button" type="button" onClick={onRetry}>Try again</button>}</div>;
}

function LoadingSkeleton({ lines = 4 }: { lines?: number }) {
  return <div className="skeleton-stack" role="status" aria-label="Loading content">{Array.from({ length: lines }, (_, index) => <span className="skeleton-line" key={index} />)}</div>;
}

function localDateTime(value: Date): string {
  const pad = (part: number) => String(part).padStart(2, "0");
  return value.getFullYear() + "-" + pad(value.getMonth() + 1) + "-" + pad(value.getDate()) + "T" + pad(value.getHours()) + ":" + pad(value.getMinutes());
}

function formatBytes(bytes: number): string {
  return bytes >= 1024 * 1024 * 1024 ? (bytes / (1024 * 1024 * 1024)).toFixed(1) + " GB" : Math.max(1, Math.round(bytes / (1024 * 1024))) + " MB";
}

function validateVideo(file: File): string | null {
  const extension = "." + (file.name.split(".").pop() || "").toLowerCase();
  if (!ACCEPTED_EXTENSIONS.includes(extension)) return "Choose an MP4, MOV, M4V, or WebM video.";
  if (file.type && !ACCEPTED_MIME_TYPES.includes(file.type)) return "This file type is not supported. Choose MP4, MOV, M4V, or WebM.";
  if (file.size > MAX_UPLOAD_BYTES) return "This video is over the 500 MB upload limit.";
  return null;
}

export function CaptionStudio({ token, onToast, onSaved }: { token: string; onToast: (message: string) => void; onSaved: () => void }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [platform, setPlatform] = useState<CaptionPlatform>("instagram");
  const [tone, setTone] = useState("warm and engaging");
  const [language, setLanguage] = useState("en");
  const [cta, setCta] = useState<"none" | "soft" | "direct">("soft");
  const [includeHashtags, setIncludeHashtags] = useState(true);
  const [result, setResult] = useState<CaptionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const generate = async (event?: FormEvent) => {
    event?.preventDefault();
    if (!title.trim()) { setError("Add a topic before generating a caption."); return; }
    setBusy(true);
    setError("");
    try {
      const generated = await apiRequest<CaptionResult>("/ai/captions", token, {
        method: "POST",
        body: JSON.stringify({ title: title.trim(), description: description.trim() || null, platform, tone, language, include_summary: true, include_hashtags: includeHashtags, call_to_action: cta }),
      });
      setResult(generated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not generate your caption.");
    } finally {
      setBusy(false);
    }
  };
  const copy = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText([result.caption, includeHashtags && result.hashtags.length ? result.hashtags.join(" ") : ""].filter(Boolean).join("\n\n"));
      onToast("Caption copied to clipboard");
    } catch {
      setError("Clipboard access is unavailable. Select and copy the caption text.");
    }
  };
  const saveDraft = async () => {
    if (!result) return;
    setSaving(true);
    setError("");
    const draftDescription = [result.caption, includeHashtags && result.hashtags.length ? result.hashtags.join(" ") : ""].filter(Boolean).join("\n\n");
    try {
      await apiRequest<StudioContent>("/content", token, {
        method: "POST",
        body: JSON.stringify({ title: result.title_suggestion || title, description: draftDescription }),
      });
      onSaved();
      onToast("Caption saved to your library as a draft");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save this draft.");
    } finally {
      setSaving(false);
    }
  };
  return <>
    <div className="section-heading">
      <div><div className="eyebrow">Your creative companion</div><h1>AI Studio</h1><p className="page-intro">Shape a caption that sounds like you, then save it as a draft.</p></div>
      <span className="badge badge-emerald">Caption generator</span>
    </div>
    <div className="studio-columns">
      <form className="card studio-panel" onSubmit={(event) => void generate(event)}>
        <div className="panel-heading"><div><h2 className="panel-title">Configure your caption</h2><p className="panel-subtitle">A little context helps the model find your voice.</p></div></div>
        <div className="field"><label htmlFor="caption-title">Topic or context</label><input id="caption-title" value={title} onChange={(event) => setTitle(event.target.value)} placeholder="A sunrise hike above the clouds" required maxLength={240} /></div>
        <div className="field"><label htmlFor="caption-description">Details to include</label><textarea id="caption-description" value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Small moments, useful details, phrases you want to keep…" maxLength={5000} /></div>
        <div className="field-grid">
          <div className="field"><label htmlFor="caption-platform">Platform</label><select id="caption-platform" value={platform} onChange={(event) => setPlatform(event.target.value as CaptionPlatform)}><option value="instagram">Instagram</option><option value="tiktok">TikTok</option><option value="youtube">YouTube</option><option value="linkedin">LinkedIn</option><option value="general">General</option></select></div>
          <div className="field"><label htmlFor="caption-language">Language code</label><input id="caption-language" value={language} onChange={(event) => setLanguage(event.target.value)} minLength={2} maxLength={12} aria-describedby="language-hint" /><span id="language-hint" className="field-hint">For example, en, es, hi, or pt.</span></div>
        </div>
        <div className="field"><label htmlFor="caption-tone">Tone</label><input id="caption-tone" value={tone} onChange={(event) => setTone(event.target.value)} minLength={2} maxLength={60} required placeholder="Warm and engaging" /></div>
        <div className="field-grid">
          <div className="field"><label htmlFor="caption-cta">Call to action</label><select id="caption-cta" value={cta} onChange={(event) => setCta(event.target.value as typeof cta)}><option value="none">No call to action</option><option value="soft">Gentle invitation</option><option value="direct">Clear and direct</option></select></div>
          <label className="check-row"><input type="checkbox" checked={includeHashtags} onChange={(event) => setIncludeHashtags(event.target.checked)} /> Include suggested hashtags</label>
        </div>
        <button className="primary-button wide-button" type="submit" disabled={busy || !title.trim()}>{busy ? "Finding the words…" : result ? "Regenerate caption" : "Generate caption"}<span aria-hidden="true">✦</span></button>
        {error && <InlineError message={error} />}
        <p className="field-hint">Suggestions are drafts. Review the wording and verify claims before publishing.</p>
      </form>
      <section className="card studio-panel" aria-live="polite">
        <div className="panel-heading"><div><h2 className="panel-title">Generated caption</h2><p className="panel-subtitle">{result ? (result.mode === "mock" ? "Sample mode · no AI provider is configured" : "Generated with your configured AI provider") : "Your result will appear here."}</p></div>{result && <button className="secondary-button compact-button" type="button" onClick={() => void copy()}>Copy</button>}</div>
        {busy ? <LoadingSkeleton lines={7} /> : result ? <>
          <div className="result-box caption-result">{result.caption}</div>
          {includeHashtags && result.hashtags.length > 0 && <div className="tag-list">{result.hashtags.map((tag) => <span className="tag" key={tag}>{tag}</span>)}</div>}
          <div className="field"><label htmlFor="caption-title-suggestion">Title idea</label><div id="caption-title-suggestion" className="result-box">{result.title_suggestion}</div></div>
          {result.summary && <div className="caption-summary"><span className="eyebrow">Short summary</span><p>{result.summary}</p></div>}
          <button className="primary-button wide-button" type="button" onClick={() => void saveDraft()} disabled={saving}>{saving ? "Saving draft…" : "Save to drafts"}<span aria-hidden="true">＋</span></button>
        </> : <div className="empty-state roomy-empty"><span className="empty-mark">✦</span><strong>Your next caption starts with context.</strong><span>Describe the video and choose a voice to see a draft here.</span></div>}
      </section>
    </div>
  </>;
}

export function MediaLibrary({ token, content, onRefresh, onToast }: { token: string; content: StudioContent[]; onRefresh: () => void; onToast: (message: string) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [view, setView] = useState<"grid" | "list">("grid");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const filtered = content.filter((item) => item.title.toLowerCase().includes(search.toLowerCase().trim()));
  const chooseFile = (nextFile?: File) => {
    if (!nextFile) return;
    const validation = validateVideo(nextFile);
    setError(validation || "");
    setFile(validation ? null : nextFile);
    if (!validation && !title.trim()) setTitle(nextFile.name.replace(/\.[^.]+$/, "").slice(0, 240));
  };
  const handleInput = (event: ChangeEvent<HTMLInputElement>) => chooseFile(event.target.files?.[0]);
  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files?.[0]);
  };
  const upload = (event: FormEvent) => {
    event.preventDefault();
    if (!file) { setError("Choose a video file first."); return; }
    const trimmedTitle = title.trim() || file.name.replace(/\.[^.]+$/, "");
    if (!trimmedTitle || trimmedTitle.length > 240) { setError("Enter a video title between 1 and 240 characters."); return; }
    setBusy(true);
    setProgress(0);
    setError("");
    const body = new FormData();
    body.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", API + "/content/upload?title=" + encodeURIComponent(trimmedTitle));
    xhr.setRequestHeader("Authorization", "Bearer " + token);
    xhr.upload.onprogress = (progressEvent) => {
      if (progressEvent.lengthComputable) setProgress(Math.round(progressEvent.loaded / progressEvent.total * 100));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        setProgress(100);
        setFile(null);
        setTitle("");
        if (inputRef.current) inputRef.current.value = "";
        onRefresh();
        onToast("Video added to your library");
      } else {
        let message = "Upload failed (" + xhr.status + "). Check your connection and retry.";
        try {
          const response: unknown = JSON.parse(xhr.responseText);
          if (response && typeof response === "object" && "detail" in response && typeof (response as { detail: unknown }).detail === "string") message = String((response as { detail: string }).detail);
        } catch { /* Keep the actionable fallback for a non-JSON server response. */ }
        setError(message);
      }
      setBusy(false);
    };
    xhr.onerror = () => { setError("Network error during upload. Your selected file is ready to retry."); setBusy(false); };
    xhr.onabort = () => { setError("Upload stopped. Select the file again to retry."); setBusy(false); };
    xhr.send(body);
  };
  return <>
    <div className="section-heading">
      <div><div className="eyebrow">Your content, gathered</div><h1>Library</h1><p className="page-intro">Keep original videos and saved references in one workspace.</p></div>
      <span className="badge">{content.length} {content.length === 1 ? "asset" : "assets"}</span>
    </div>
    <section className="card upload-card">
      <div className="upload-heading"><div><h2 className="panel-title">Add an original video</h2><p className="panel-subtitle">Private upload through a short-lived signed media link.</p></div><span className="badge">Up to 500 MB</span></div>
      <form id="video-upload-form" onSubmit={upload}>
        <label className={"drop-zone" + (dragging ? " is-dragging" : "")} htmlFor="video-upload" onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={handleDrop}>
          <input ref={inputRef} id="video-upload" className="visually-hidden" type="file" accept="video/mp4,video/quicktime,video/x-m4v,video/webm,.mp4,.mov,.m4v,.webm" onChange={handleInput} aria-label="Choose a video file" />
          <span className="upload-glyph" aria-hidden="true">↑</span><strong>{file ? file.name : "Drop a video here or choose a file"}</strong>
          <span>{file ? formatBytes(file.size) + " selected" : "MP4, MOV, M4V, or WebM · maximum 500 MB"}</span>
          <span className="secondary-button compact-button">Browse files</span>
        </label>
        <div className="upload-form-row"><div className="field"><label htmlFor="video-title">Video title</label><input id="video-title" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={240} placeholder="Give your video a name" required /></div><button className="primary-button" type="submit" disabled={busy || !file}>{busy ? "Uploading…" : "Upload video"}<span aria-hidden="true">↑</span></button></div>
        {busy && <div className="progress-wrap" role="status" aria-live="polite"><div className="progress-label"><span>Uploading securely</span><span>{progress}%</span></div><div className="progress-track" role="progressbar" aria-label="Video upload progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}><span style={{ width: progress + "%" }} /></div></div>}
        {error && <InlineError message={error} onRetry={file ? () => { const form = document.getElementById("video-upload-form"); if (form instanceof HTMLFormElement) form.requestSubmit(); } : undefined} />}
        <p className="field-hint">By uploading, you confirm that you own this media or have permission to use it. Uploads are served with short-lived signed links.</p>
      </form>
    </section>
    <div className="library-toolbar"><label className="search-field"><span aria-hidden="true">⌕</span><input aria-label="Search library" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search your library" /></label><div className="view-toggle" role="group" aria-label="Library layout"><button className={view === "grid" ? "selected" : ""} type="button" onClick={() => setView("grid")} aria-pressed={view === "grid"}>Grid</button><button className={view === "list" ? "selected" : ""} type="button" onClick={() => setView("list")} aria-pressed={view === "list"}>List</button></div></div>
    {filtered.length > 0 ? <div className={view === "grid" ? "asset-grid" : "asset-list"}>{filtered.map((item) => <article className={"card asset-card " + (view === "list" ? "asset-card-list" : "")} key={item.id}>
      <div className="asset-preview">{item.origin === "upload" && item.media_url ? <video src={item.media_url} controls preload="metadata" aria-label={"Preview of " + item.title} /> : item.thumbnail_url ? <img src={item.thumbnail_url} alt={"Thumbnail for " + item.title} /> : <span className="preview-placeholder" aria-hidden="true">▶</span>}<span className="asset-origin">{item.origin === "discovery" ? "Reference" : item.status}</span></div>
      <div className="asset-copy"><div className="asset-title">{item.title}</div><div className="asset-meta"><span>{item.origin === "discovery" ? "Saved YouTube reference" : item.origin === "manual" ? "Caption draft" : "Original video"}</span><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleDateString()}</time></div>{item.description && <p className="asset-description">{item.description}</p>}</div>
    </article>)}</div> : <div className="card empty-state roomy-empty"><span className="empty-mark">▧</span><strong>{search ? "No assets match that search." : "Your library is ready for its first video."}</strong><span>{search ? "Try another title or clear your search." : "Upload a video you own or save a reference from Inspiration."}</span></div>}
  </>;
}

function buildMonthDays(month: Date): Date[] {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const mondayOffset = (first.getDay() + 6) % 7;
  const start = new Date(first);
  start.setDate(first.getDate() - mondayOffset);
  return Array.from({ length: 42 }, (_, index) => {
    const day = new Date(start);
    day.setDate(start.getDate() + index);
    return day;
  });
}

function nextWeekdayAtUtc(weekday: string, hour: number): Date {
  const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const target = weekdays.indexOf(weekday);
  const now = new Date();
  const currentUtcDay = (now.getUTCDay() + 6) % 7;
  let daysAhead = (target - currentUtcDay + 7) % 7;
  const candidate = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), hour));
  if (daysAhead === 0 && candidate <= now) daysAhead = 7;
  candidate.setUTCDate(candidate.getUTCDate() + daysAhead);
  return candidate;
}

export function PublishingCalendar({ token, content, schedules, accounts, onRefresh, onToast }: {
  token: string;
  content: StudioContent[];
  schedules: StudioSchedule[];
  accounts: StudioAccount[];
  onRefresh: () => void;
  onToast: (message: string) => void;
}) {
  const [tab, setTab] = useState<"calendar" | "approvals">("calendar");
  const [calendarMode, setCalendarMode] = useState<"month" | "week" | "drafts" | "content">("month");
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [selectedDate, setSelectedDate] = useState("");
  const [contentId, setContentId] = useState("");
  const [accountId, setAccountId] = useState("");
  const [publishAt, setPublishAt] = useState("");
  const [caption, setCaption] = useState("");
  const [bestTimes, setBestTimes] = useState<BestTimes | null>(null);
  const [scheduleError, setScheduleError] = useState("");
  const [bestTimeError, setBestTimeError] = useState("");
  const [saving, setSaving] = useState(false);
  const [pendingAction, setPendingAction] = useState("");
  const [selectedThread, setSelectedThread] = useState("");
  const [comments, setComments] = useState<ReviewComment[]>([]);
  const [collaborators, setCollaborators] = useState<ScheduleCollaborator[]>([]);
  const [commentsLoading, setCommentsLoading] = useState(false);
  const [commentsError, setCommentsError] = useState("");
  const [collaboratorsError, setCollaboratorsError] = useState("");
  const [collaboratorEmail, setCollaboratorEmail] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [replyTo, setReplyTo] = useState<string | null>(null);
  const [requestingChanges, setRequestingChanges] = useState<string | null>(null);
  const [collaboratorBusy, setCollaboratorBusy] = useState(false);
  const plannerVideoRef = useRef<HTMLSelectElement>(null);
  const ownedVideos = content.filter((item) => item.origin === "upload" && item.media_url);
  const days = useMemo(() => buildMonthDays(month), [month]);
  const futureWeekStart = useMemo(() => {
    const start = new Date(month.getFullYear(), month.getMonth(), 1);
    start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
    return Array.from({ length: 7 }, (_, index) => { const date = new Date(start); date.setDate(start.getDate() + index); return date; });
  }, [month]);
  const pendingSchedules = schedules.filter((item) => item.approval_required && item.status !== "published");
  useEffect(() => {
    let active = true;
    setBestTimeError("");
    void apiRequest<BestTimes>("/analytics/best-times", token)
      .then((result) => { if (active) setBestTimes(result); })
      .catch((cause) => { if (active) setBestTimeError(cause instanceof Error ? cause.message : "Could not load posting recommendations."); });
    return () => { active = false; };
  }, [token]);
  useEffect(() => {
    if (!selectedDate) return;
    plannerVideoRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSelectedDate("");
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [selectedDate]);
  useEffect(() => {
    if (!selectedThread) { setComments([]); setCollaborators([]); return; }
    let active = true;
    setCommentsLoading(true);
    setCommentsError("");
    setCollaboratorsError("");
    void Promise.all([
      apiRequest<ReviewComment[]>("/publishing/schedules/" + selectedThread + "/comments", token),
      apiRequest<ScheduleCollaborator[]>("/publishing/schedules/" + selectedThread + "/collaborators", token),
    ])
      .then(([items, people]) => { if (active) { setComments(items); setCollaborators(people); } })
      .catch((cause) => {
        if (active) {
          const message = cause instanceof Error ? cause.message : "Could not load review details.";
          setCommentsError(message);
          setCollaboratorsError(message);
        }
      })
      .finally(() => { if (active) setCommentsLoading(false); });
    return () => { active = false; };
  }, [selectedThread, token]);
  const openPlanner = (date: Date) => {
    setSelectedDate(localDateTime(date).slice(0, 10));
    setPublishAt(localDateTime(date.getTime() > Date.now() ? date : new Date(Date.now() + 60 * 60 * 1000)));
    setScheduleError("");
    setTab("calendar");
  };
  const schedulePost = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setScheduleError("");
    try {
      await apiRequest<StudioSchedule>("/publishing/schedules", token, {
        method: "POST",
        body: JSON.stringify({ content_id: contentId, social_account_id: accountId || null, publish_at: new Date(publishAt).toISOString(), caption, approval_required: true }),
      });
      setSelectedDate("");
      setCaption("");
      setContentId("");
      onRefresh();
      onToast("Added to your calendar for review");
    } catch (cause) {
      setScheduleError(cause instanceof Error ? cause.message : "Could not schedule this post.");
    } finally {
      setSaving(false);
    }
  };
  const updateApproval = async (schedule: StudioSchedule, approved: boolean) => {
    setPendingAction(schedule.id);
    try {
      await apiRequest<StudioSchedule>("/publishing/schedules/" + schedule.id + "/approval", token, { method: "POST", body: JSON.stringify({ approved }) });
      onRefresh();
      onToast(approved ? "Post approved" : "Approval removed");
    } catch (cause) {
      onToast(cause instanceof Error ? cause.message : "Could not update this approval");
    } finally {
      setPendingAction("");
    }
  };
  const cancelSchedule = async (schedule: StudioSchedule) => {
    setPendingAction(schedule.id);
    try {
      await apiRequest<void>("/publishing/schedules/" + schedule.id, token, { method: "DELETE" });
      onRefresh();
      onToast("Post removed from the publishing queue");
    } catch (cause) {
      onToast(cause instanceof Error ? cause.message : "Could not cancel this post");
    } finally {
      setPendingAction("");
    }
  };
  const sendComment = async (event: FormEvent, schedule: StudioSchedule, requestChanges = false) => {
    event.preventDefault();
    setPendingAction(schedule.id);
    setCommentsError("");
    try {
      const saved = await apiRequest<ReviewComment>("/publishing/schedules/" + schedule.id + "/comments", token, {
        method: "POST",
        body: JSON.stringify({ body: commentBody.trim(), parent_id: replyTo }),
      });
      const nextComments = [...comments, saved];
      setComments(nextComments);
      setCommentBody("");
      setReplyTo(null);
      if (requestChanges) {
        await apiRequest<StudioSchedule>("/publishing/schedules/" + schedule.id + "/approval", token, { method: "POST", body: JSON.stringify({ approved: false }) });
        setRequestingChanges(null);
        onRefresh();
        onToast("Review note sent and approval cleared");
      }
    } catch (cause) {
      setCommentsError(cause instanceof Error ? cause.message : "Could not save this review note.");
    } finally {
      setPendingAction("");
    }
  };
  const addCollaborator = async (event: FormEvent, schedule: StudioSchedule) => {
    event.preventDefault();
    setCollaboratorBusy(true);
    setCollaboratorsError("");
    try {
      const added = await apiRequest<ScheduleCollaborator>("/publishing/schedules/" + schedule.id + "/collaborators", token, {
        method: "POST",
        body: JSON.stringify({ email: collaboratorEmail.trim() }),
      });
      setCollaborators((current) => [...current, added]);
      setCollaboratorEmail("");
    } catch (cause) {
      setCollaboratorsError(cause instanceof Error ? cause.message : "Could not add this reviewer.");
    } finally {
      setCollaboratorBusy(false);
    }
  };
  const removeCollaborator = async (schedule: StudioSchedule, collaborator: ScheduleCollaborator) => {
    setCollaboratorBusy(true);
    setCollaboratorsError("");
    try {
      await apiRequest<void>("/publishing/schedules/" + schedule.id + "/collaborators/" + collaborator.user_id, token, { method: "DELETE" });
      setCollaborators((current) => current.filter((item) => item.user_id !== collaborator.user_id));
    } catch (cause) {
      setCollaboratorsError(cause instanceof Error ? cause.message : "Could not remove this reviewer.");
    } finally {
      setCollaboratorBusy(false);
    }
  };
  const setRecommendedTime = (weekday: string, hour: number) => {
    const recommended = nextWeekdayAtUtc(weekday, hour);
    setPublishAt(localDateTime(recommended));
    setSelectedDate(localDateTime(recommended).slice(0, 10));
    setScheduleError("");
    setTab("calendar");
    setCalendarMode("month");
  };
  const weekDays = calendarMode === "week" ? futureWeekStart : days;
  const draftItems = content.filter((item) => item.status === "draft" || item.status === "inspiration" || item.origin === "manual");
  const eventList = (day: Date) => schedules.filter((item) => new Date(item.publish_at).toDateString() === day.toDateString());
  const hourLabel = (hour: number) => new Date(Date.UTC(2024, 0, 1, hour)).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", timeZone: "UTC" });

  return <>
    <div className="section-heading">
      <div><div className="eyebrow">Publishing rhythm</div><h1>Calendar</h1><p className="page-intro">Plan content, review approvals, and choose a time that works.</p></div>
      <button className="primary-button" type="button" onClick={() => openPlanner(new Date(Date.now() + 60 * 60 * 1000))}>＋ Plan a post</button>
    </div>
    <div className="segmented-control" role="tablist" aria-label="Publishing views">
      <button type="button" role="tab" aria-selected={tab === "calendar"} className={tab === "calendar" ? "active" : ""} onClick={() => setTab("calendar")}>Calendar</button>
      <button type="button" role="tab" aria-selected={tab === "approvals"} className={tab === "approvals" ? "active" : ""} onClick={() => setTab("approvals")}>Approvals <span className="tab-count">{pendingSchedules.filter((item) => !item.approved).length}</span></button>
    </div>
    {tab === "calendar" ? <div className="calendar-layout">
      <section className="card calendar-card">
        <div className="calendar-header">
          <div className="calendar-month-title"><h2>{calendarMode === "drafts" ? "Your drafts" : calendarMode === "content" ? "All content" : month.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</h2><span className="field-hint">{calendarMode === "drafts" ? draftItems.length + " drafts" : calendarMode === "content" ? content.length + " assets" : schedules.length + " scheduled posts"}</span></div>
          <div className="calendar-controls"><div className="view-toggle" role="group" aria-label="Calendar and content views"><button type="button" className={calendarMode === "month" ? "selected" : ""} aria-pressed={calendarMode === "month"} onClick={() => setCalendarMode("month")}>Month</button><button type="button" className={calendarMode === "week" ? "selected" : ""} aria-pressed={calendarMode === "week"} onClick={() => setCalendarMode("week")}>Week</button><button type="button" className={calendarMode === "drafts" ? "selected" : ""} aria-pressed={calendarMode === "drafts"} onClick={() => setCalendarMode("drafts")}>Drafts</button><button type="button" className={calendarMode === "content" ? "selected" : ""} aria-pressed={calendarMode === "content"} onClick={() => setCalendarMode("content")}>Content</button></div><button className="icon-button" type="button" aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>‹</button><button className="icon-button" type="button" aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>›</button></div>
        </div>
        {calendarMode === "month" || calendarMode === "week" ? <>
        <div className="calendar-grid calendar-weekdays">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((name) => <div key={name}>{name}</div>)}</div>
        <div className="calendar-grid calendar-days">{weekDays.map((day) => {
          const events = eventList(day);
          const inMonth = day.getMonth() === month.getMonth();
          const isToday = day.toDateString() === new Date().toDateString();
          return <button type="button" key={day.toISOString()} className={"calendar-day" + (inMonth ? "" : " outside-month") + (isToday ? " today" : "")} onClick={() => openPlanner(day)} aria-label={"Schedule a post on " + day.toLocaleDateString()}>
            <span className="calendar-day-number">{day.getDate()}</span>
            <span className="calendar-events">{events.slice(0, 2).map((event) => <span className={"calendar-event " + event.status} key={event.id} title={event.content_title}>{event.content_title}</span>)}{events.length > 2 && <span className="calendar-overflow">+{events.length - 2} more</span>}</span>
          </button>;
        })}</div>
        <div className="calendar-legend"><span><i className="legend-dot scheduled" /> Scheduled</span><span><i className="legend-dot draft" /> Needs review</span><span><i className="legend-dot published" /> Published</span></div>
        </> : <div className="calendar-content-view">{(calendarMode === "drafts" ? draftItems : content).map((item) => <article className="schedule-content-row" key={item.id}><span className="content-row-icon">▶</span><span><strong>{item.title}</strong><small>{item.status} · {item.origin}</small></span>{item.origin === "upload" && <button className="secondary-button compact-button" type="button" onClick={() => { setContentId(item.id); openPlanner(new Date(Date.now() + 60 * 60 * 1000)); }}>Schedule</button>}</article>)}{!(calendarMode === "drafts" ? draftItems : content).length && <div className="empty-inline">No items in this view yet.</div>}</div>}
      </section>
      <aside className="calendar-aside">
        <section className="card side-panel"><div className="panel-heading"><div><h2 className="panel-title">Recommended times</h2><p className="panel-subtitle">Based on reported post engagement.</p></div></div>
          {bestTimeError ? <InlineError message={bestTimeError} onRetry={() => { setBestTimes(null); setBestTimeError(""); void apiRequest<BestTimes>("/analytics/best-times", token).then(setBestTimes).catch((cause) => setBestTimeError(cause instanceof Error ? cause.message : "Could not load posting recommendations.")); }} /> : !bestTimes ? <LoadingSkeleton lines={2} /> : bestTimes.status === "insufficient_data" ? <div className="empty-inline">Personal recommendations appear after three posts with publish-time metrics.</div> : <div className="recommendation-list">{bestTimes.recommendations.map((slot) => <button type="button" className="recommendation" key={slot.weekday + slot.hour_utc} onClick={() => setRecommendedTime(slot.weekday, slot.hour_utc)}><span><strong>{slot.weekday}</strong><small>{slot.sample_posts} {slot.sample_posts === 1 ? "post" : "posts"} · {slot.average_engagement_rate.toLocaleString(undefined, { style: "percent", maximumFractionDigits: 1 })} engagement</small></span><b>{hourLabel(slot.hour_utc)} UTC</b></button>)}</div>}
        </section>
        <section className="card side-panel"><div className="panel-heading"><div><h2 className="panel-title">Your upcoming posts</h2><p className="panel-subtitle">Next scheduled moments.</p></div></div>
          <div className="upcoming-list">{schedules.filter((item) => item.status === "scheduled" || item.status === "failed").slice(0, 5).map((item) => <article className="upcoming-item" key={item.id}><div className="upcoming-date"><strong>{new Date(item.publish_at).toLocaleDateString(undefined, { day: "2-digit" })}</strong><span>{new Date(item.publish_at).toLocaleDateString(undefined, { month: "short" })}</span></div><div className="upcoming-copy"><strong>{item.content_title}</strong><span>{new Date(item.publish_at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}</span></div><span className={"status-pill " + item.status}>{item.approved ? "Ready" : "Review"}</span></article>)}
            {!schedules.some((item) => item.status === "scheduled" || item.status === "failed") && <div className="empty-inline">Your calendar is clear. Schedule a video when you’re ready.</div>}
          </div>
        </section>
        <section className="card side-panel"><div className="side-panel-title">Drafts & content</div><div className="side-link-row"><button type="button" onClick={() => setCalendarMode("drafts")}>Drafts <span>{draftItems.length}</span></button><button type="button" onClick={() => setCalendarMode("content")}>All content <span>{content.length}</span></button></div></section>
      </aside>
    </div> : <section className="approval-list">
      <div className="approval-intro"><div><h2>Publishing approvals</h2><p>Preview each reel, add review notes, and approve when it’s ready.</p></div><span className="badge">{pendingSchedules.filter((item) => !item.approved).length} awaiting review</span></div>
      {pendingSchedules.map((item) => {
        const media = content.find((entry) => entry.id === item.content_id);
        const threadOpen = selectedThread === item.id;
        return <article className="card approval-card" key={item.id}>
          <div className="reel-preview">{media?.media_url || item.media_url ? <video src={media?.media_url || item.media_url || undefined} controls preload="metadata" aria-label={"Preview reel: " + item.content_title} /> : <div className="preview-placeholder"><span>▶</span><small>Video preview unavailable</small></div>}</div>
          <div className="approval-details"><div className="approval-card-head"><div><span className="eyebrow">{item.approved ? "Approved" : "Needs your review"}</span><h3>{item.content_title}</h3></div><span className={"status-pill " + item.status}>{item.status}</span></div>
            <p className="approval-caption">{item.caption}</p><div className="approval-meta"><span>◷ {new Date(item.publish_at).toLocaleString()}</span><span className="platform-chip">Instagram</span>{!item.is_owner && <span className="platform-chip">Collaborator review</span>}</div>{item.last_error && <InlineError message={item.last_error} />}
            <div className="approval-action-bar">{item.is_owner && <button className="primary-button" type="button" disabled={pendingAction === item.id || item.approved} onClick={() => void updateApproval(item, true)}>{item.approved ? "Approved" : pendingAction === item.id ? "Saving…" : "Approve"}</button>}<button className="secondary-button" type="button" disabled={pendingAction === item.id} onClick={() => { setRequestingChanges(requestingChanges === item.id ? null : item.id); setSelectedThread(item.id); }}>{requestingChanges === item.id ? "Close request" : "Request changes"}</button><button className="text-button" type="button" onClick={() => { setSelectedThread(threadOpen ? "" : item.id); setRequestingChanges(null); }}>{threadOpen ? "Hide review thread" : "Review thread"}</button></div>
            {requestingChanges === item.id && <form className="comment-form request-change-form" onSubmit={(event) => void sendComment(event, item, true)}><label htmlFor={"change-note-" + item.id}>What should change?</label><textarea id={"change-note-" + item.id} value={commentBody} onChange={(event) => setCommentBody(event.target.value)} maxLength={2000} required placeholder="Add a note for the next review…" /><button className="secondary-button" type="submit" disabled={pendingAction === item.id || !commentBody.trim()}>{pendingAction === item.id ? "Sending…" : "Send request and clear approval"}</button></form>}
            {threadOpen && <div className="review-thread"><div className="thread-heading"><h4>Review thread</h4><span>Shared with {collaborators.length} {collaborators.length === 1 ? "collaborator" : "collaborators"}.</span></div>{commentsLoading ? <LoadingSkeleton lines={2} /> : commentsError ? <InlineError message={commentsError} onRetry={() => setSelectedThread(item.id)} /> : comments.length ? <div className="thread-messages">{comments.map((comment) => <article className={"thread-message" + (comment.parent_id ? " is-reply" : "")} key={comment.id}><div className="thread-avatar">{comment.author_name.slice(0, 1).toUpperCase()}</div><div><div className="thread-author">{comment.author_name}<time dateTime={comment.created_at}>{new Date(comment.created_at).toLocaleString()}</time></div><p>{comment.body}</p><button type="button" className="text-button" onClick={() => { setReplyTo(comment.id); setRequestingChanges(null); }}>Reply</button></div></article>)}</div> : <div className="empty-inline">No review notes yet.</div>}
              <div className="collaborator-list">{collaborators.map((person) => <div className="collaborator-row" key={person.user_id}><span className="thread-avatar">{person.full_name.slice(0, 1).toUpperCase()}</span><span><strong>{person.full_name}</strong><small>{person.email}</small></span>{item.is_owner && <button type="button" className="text-button" disabled={collaboratorBusy} onClick={() => void removeCollaborator(item, person)}>Remove</button>}</div>)}</div>
              {item.is_owner && <form className="collaborator-form" onSubmit={(event) => void addCollaborator(event, item)}><label htmlFor={"collaborator-" + item.id}>Add a ReelGenius reviewer by email</label><div className="collaborator-entry"><input id={"collaborator-" + item.id} type="email" value={collaboratorEmail} onChange={(event) => setCollaboratorEmail(event.target.value)} required placeholder="reviewer@studio.com" /><button className="secondary-button compact-button" type="submit" disabled={collaboratorBusy}>{collaboratorBusy ? "Adding…" : "Add"}</button></div><span className="field-hint">They need an existing ReelGenius account. Only this scheduled post is shared.</span></form>}
              {collaboratorsError && <InlineError message={collaboratorsError} />}
              {replyTo && <div className="replying-to">Replying to a review note <button type="button" className="text-button" onClick={() => setReplyTo(null)}>Cancel</button></div>}
              <form className="comment-form" onSubmit={(event) => void sendComment(event, item)}><label htmlFor={"comment-" + item.id}>{replyTo ? "Your reply" : "Add a review note"}</label><textarea id={"comment-" + item.id} value={commentBody} onChange={(event) => setCommentBody(event.target.value)} maxLength={2000} required placeholder="Share specific, helpful feedback…" /><button className="secondary-button" type="submit" disabled={pendingAction === item.id || !commentBody.trim()}>{pendingAction === item.id ? "Posting…" : "Post note"}</button></form>
            </div>}
            {item.is_owner && <button className="text-button cancel-post" type="button" disabled={pendingAction === item.id} onClick={() => void cancelSchedule(item)}>Remove from queue</button>}
          </div>
        </article>;
      })}
      {!pendingSchedules.length && <div className="card empty-state roomy-empty"><span className="empty-mark">✓</span><strong>Nothing is waiting for review.</strong><span>New scheduled posts will appear here.</span></div>}
      <p className="field-hint">This API currently scopes review notes to the schedule owner. Workspace member roles and cross-user collaborator access are not available yet.</p>
    </section>}
    {selectedDate && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelectedDate(""); }}><section className="planner-modal" role="dialog" aria-modal="true" aria-labelledby="planner-title">
      <div className="modal-heading"><div><span className="eyebrow">Plan your next post</span><h2 id="planner-title">Schedule for review</h2></div><button className="icon-button" type="button" aria-label="Close planner" onClick={() => setSelectedDate("")}>×</button></div>
      <form onSubmit={(event) => void schedulePost(event)}>
        <div className="field"><label htmlFor="schedule-video">Original video</label><select ref={plannerVideoRef} id="schedule-video" value={contentId} onChange={(event) => setContentId(event.target.value)} required><option value="">Choose an uploaded video…</option>{ownedVideos.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></div>
        <div className="field"><label htmlFor="schedule-account">Instagram account</label><select id="schedule-account" value={accountId} onChange={(event) => setAccountId(event.target.value)}><option value="">Save as a manual reminder</option>{accounts.map((account) => <option key={account.id} value={account.id}>{account.display_name} · {account.is_eligible ? "API eligible" : "not eligible"}</option>)}</select><span className="field-hint">Automatic publishing needs an eligible Instagram account and publicly reachable media.</span></div>
        <div className="field"><label htmlFor="schedule-time">Date and time</label><input id="schedule-time" type="datetime-local" value={publishAt} min={localDateTime(new Date())} onChange={(event) => setPublishAt(event.target.value)} required /></div>
        <div className="field"><label htmlFor="schedule-caption">Caption</label><textarea id="schedule-caption" value={caption} onChange={(event) => setCaption(event.target.value)} maxLength={2200} required placeholder="Write a caption or bring one over from AI Studio…" /></div>
        {scheduleError && <InlineError message={scheduleError} />}
        {!ownedVideos.length && <div className="empty-inline">Upload an original video in Library before scheduling.</div>}
        <div className="modal-actions"><button className="secondary-button" type="button" onClick={() => setSelectedDate("")}>Cancel</button><button className="primary-button" type="submit" disabled={saving || !ownedVideos.length || !contentId}>{saving ? "Saving…" : "Add to calendar"}</button></div>
      </form>
    </section></div>}
  </>;
}

export function AnalyticsDashboard({ token, summary, weekly, accounts }: { token: string; summary: StudioSummary; weekly: WeeklyPoint[]; accounts: StudioAccount[] }) {
  const [range, setRange] = useState(7);
  const [metric, setMetric] = useState<"views" | "interactions">("views");
  const [sortBy, setSortBy] = useState<"interactions" | "views" | "engagement">("interactions");
  const [trend, setTrend] = useState(weekly);
  const [bestTimes, setBestTimes] = useState<BestTimes | null>(null);
  const [posts, setPosts] = useState<PostMetric[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [nextTrend, nextBestTimes, nextPosts] = await Promise.all([
        apiRequest<WeeklyPoint[]>("/analytics/weekly?days=" + range, token),
        apiRequest<BestTimes>("/analytics/best-times", token),
        apiRequest<PostMetric[]>("/analytics/posts", token),
      ]);
      setTrend(nextTrend);
      setBestTimes(nextBestTimes);
      setPosts(nextPosts);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load analytics.");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { void load(); }, [range, token]);
  const latestPosts = useMemo(() => {
    const latest = new Map<string, PostMetric>();
    for (const post of posts) {
      const key = (post.content_id || post.title) + ":" + (post.social_account_id || post.platform || "unlinked");
      const previous = latest.get(key);
      if (!previous || new Date(post.captured_at) > new Date(previous.captured_at)) latest.set(key, post);
    }
    return Array.from(latest.values());
  }, [posts]);
  const platformLabels: { id: NonNullable<PostMetric["platform"]>; label: string }[] = [
    { id: "instagram", label: "Instagram" }, { id: "tiktok", label: "TikTok" }, { id: "youtube", label: "YouTube" }, { id: "facebook", label: "Facebook" }, { id: "linkedin", label: "LinkedIn" },
  ];
  const platformStats = platformLabels.map((platform) => {
    const isConnected = accounts.some((account) => account.platform === platform.id);
    const metrics = latestPosts.filter((post) => post.platform === platform.id);
    return { ...platform, isConnected, metrics, views: metrics.reduce((sum, post) => sum + post.views, 0), engagement: metrics.reduce((sum, post) => sum + post.likes + post.comments + post.shares, 0) };
  });
  const topPosts = [...latestPosts].sort((a, b) => {
    if (sortBy === "views") return b.views - a.views;
    if (sortBy === "engagement") return b.engagement_rate - a.engagement_rate;
    return (b.likes + b.comments + b.shares) - (a.likes + a.comments + a.shares);
  }).slice(0, 8);
  const values = trend.map((day) => metric === "views" ? day.views : day.likes + day.comments);
  const maxValue = Math.max(1, ...values);
  const coords = values.map((value, index) => ({ x: 24 + index * (492 / Math.max(values.length - 1, 1)), y: 150 - value / maxValue * 116 }));
  const line = coords.map((point, index) => (index ? "L" : "M") + point.x + " " + point.y).join(" ");
  const area = coords.length ? line + " L516 154 L24 154 Z" : "";
  const total = values.reduce((sum, value) => sum + value, 0);
  const recommendedSlot = bestTimes?.recommendations[0];
  return <>
    <div className="section-heading"><div><div className="eyebrow">Learn from what lands</div><h1>Analytics</h1><p className="page-intro">A clear view of metrics reported by your connected channels.</p></div><select className="range-select" aria-label="Analytics time range" value={range} onChange={(event) => setRange(Number(event.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option></select></div>
    {error && <InlineError message={error} onRetry={() => void load()} />}
    <div className="metric-card-grid">{platformStats.map((platform) => <article className="card metric-card" key={platform.id}><div className="metric-platform"><span className={"platform-mark " + platform.id}>{platform.label.slice(0, 1)}</span><strong>{platform.label}</strong><span className={"connection-indicator " + (platform.isConnected ? "connected" : "")}>{platform.isConnected ? "Connected" : "Not connected"}</span></div><div className="metric-primary">{platform.isConnected ? platform.views.toLocaleString() : "—"}</div><div className="metric-caption">{platform.isConnected ? (platform.metrics.length ? "reported views · " + platform.engagement.toLocaleString() + " interactions" : "No metrics reported yet") : "Connect an account to see metrics"}</div></article>)}</div>
    <div className="analytics-layout">
      <section className="card panel analytics-chart-panel"><div className="panel-heading"><div><h2 className="panel-title">Performance trend</h2><p className="panel-subtitle">Daily totals from authorized social account insights.</p></div><div className="view-toggle" role="group" aria-label="Chart metric"><button type="button" className={metric === "views" ? "selected" : ""} aria-pressed={metric === "views"} onClick={() => setMetric("views")}>Views</button><button type="button" className={metric === "interactions" ? "selected" : ""} aria-pressed={metric === "interactions"} onClick={() => setMetric("interactions")}>Interactions</button></div></div>
        <div className="chart-total">{loading ? "…" : total.toLocaleString()} <span>{metric === "views" ? "views" : "likes + comments"} in {range} days</span></div>
        <div className="chart-area analytics-chart"><svg viewBox="0 0 540 180" preserveAspectRatio="none" role="img" aria-label={(metric === "views" ? "Views" : "Interactions") + " over the last " + range + " days"}><defs><linearGradient id="analyticsFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#46a17b" stopOpacity=".28" /><stop offset="1" stopColor="#46a17b" stopOpacity="0" /></linearGradient></defs>{[25, 65, 105, 145].map((y) => <line key={y} x1="24" x2="516" y1={y} y2={y} className="chart-gridline" />)}{coords.length > 1 && <><path d={area} className="chart-fill" /><path d={line} className="chart-line" />{coords.map((point, index) => <circle key={trend[index].date} cx={point.x} cy={point.y} r={range === 7 ? 3 : 1.7} className="chart-point" />)}</>}{trend[0] && <text x="24" y="174" className="chart-label">{new Date(trend[0].date + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })}</text>}{trend.length > 1 && <text x="516" y="174" textAnchor="end" className="chart-label">{new Date(trend[trend.length - 1].date + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })}</text>}</svg>{!loading && total === 0 && <div className="chart-empty">No metrics in this date range. Connect an account or ingest authorized insights.</div>}</div>
        {loading && <LoadingSkeleton lines={2} />}
      </section>
      <section className="card panel timing-panel"><div className="panel-heading"><div><h2 className="panel-title">Recommended posting times</h2><p className="panel-subtitle">Based on your published post history.</p></div><span className="badge badge-emerald">Personalized</span></div>{loading ? <LoadingSkeleton lines={3} /> : bestTimes?.status === "ready" ? <div className="recommendation-list">{bestTimes.recommendations.map((slot) => <div className="recommendation static-recommendation" key={slot.weekday + slot.hour_utc}><span><strong>{slot.weekday}</strong><small>{slot.sample_posts} {slot.sample_posts === 1 ? "post" : "posts"} · {slot.average_engagement_rate.toLocaleString(undefined, { style: "percent", maximumFractionDigits: 1 })} average engagement</small></span><b>{new Date(Date.UTC(2024, 0, 1, slot.hour_utc)).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", timeZone: "UTC" })} UTC</b></div>)}</div> : <div className="empty-inline">{bestTimes ? "Personalized times appear after three posts with original publish-time metrics." : "Posting time recommendations are not available."}</div>}
        {recommendedSlot && <p className="field-hint">Your strongest current slot is {recommendedSlot.weekday} at {new Date(Date.UTC(2024, 0, 1, recommendedSlot.hour_utc)).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", timeZone: "UTC" })} UTC.</p>}</section>
    </div>
    <section className="card panel top-posts-panel"><div className="panel-heading"><div><h2 className="panel-title">Top-performing reels</h2><p className="panel-subtitle">Choose a reported metric to rank your posts.</p></div><span className="badge">Latest metric per post</span></div>{topPosts.length ? <div className="table-wrap"><table className="data-table"><thead><tr><th>Reel</th><th>Platform</th><th><button className="table-sort" type="button" aria-label="Sort by views" onClick={() => setSortBy("views")}>Views{sortBy === "views" ? " ↓" : ""}</button></th><th>Likes</th><th>Comments</th><th><button className="table-sort" type="button" aria-label="Sort by engagement rate" onClick={() => setSortBy("engagement")}>Engagement{sortBy === "engagement" ? " ↓" : ""}</button></th><th><button className="table-sort" type="button" aria-label="Sort by interactions" onClick={() => setSortBy("interactions")}>Interactions{sortBy === "interactions" ? " ↓" : ""}</button></th></tr></thead><tbody>{topPosts.map((post) => <tr key={(post.content_id || post.title) + (post.social_account_id || "") + post.captured_at}><td><strong>{post.title}</strong><small>{new Date(post.captured_at).toLocaleDateString()}</small></td><td><span className="platform-chip">{post.platform || "Unlinked"}</span></td><td>{post.views.toLocaleString()}</td><td>{post.likes.toLocaleString()}</td><td>{post.comments.toLocaleString()}</td><td>{post.engagement_rate.toLocaleString(undefined, { style: "percent", maximumFractionDigits: 1 })}</td><td>{(post.likes + post.comments + post.shares).toLocaleString()}</td></tr>)}</tbody></table></div> : <div className="empty-state roomy-empty"><strong>No reel metrics to rank yet.</strong><span>Once your connected platform reports metrics, top posts will appear here.</span></div>}</section>
    <p className="field-hint analytics-footnote">ReelGenius displays metrics supplied by connected services. It does not estimate or fabricate audience results.</p>
  </>;
}
