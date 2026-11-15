import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ShieldCheck,
  MessageSquare,
  Files,
  Activity,
  Settings,
  ArrowUp,
  ArrowUpRight,
  Plus,
  Search,
  FileText,
  Trash2,
  KeyRound,
  LogOut,
  X,
  ChevronRight,
  LoaderCircle,
  Square,
  Upload,
  Check,
  LockKeyhole,
} from "lucide-react";
import "./style.css";
type Workspace = { id: string; name: string; role: string };
type Me = {
  email: string;
  csrf: string;
  ai_mode: string;
  workspaces: Workspace[];
};
type Doc = {
  id: string;
  name: string;
  status: string;
  error: string | null;
  created_at: string;
};
type Event = {
  id: string;
  action: string;
  actor: string;
  resource_id: string;
  outcome: string;
  created_at: string;
  request_id: string;
};
type Source = { id: string; name: string; text: string; number: number };
type Config = {
  budget: number;
  used: number;
  mode: string;
  members: { id: string; email: string; role: string }[];
  keys: {
    id: string;
    name: string;
    scopes: string[];
    revoked: boolean;
    expires_at: string;
  }[];
};
function App() {
  const [me, setMe] = useState<Me | null>(null),
    [boot, setBoot] = useState(true),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [wid, setWid] = useState(""),
    [page, setPage] = useState("Ask"),
    [docs, setDocs] = useState<Doc[]>([]),
    [events, setEvents] = useState<Event[]>([]),
    [config, setConfig] = useState<Config | null>(null),
    [question, setQuestion] = useState(""),
    [answer, setAnswer] = useState(""),
    [sources, setSources] = useState<Source[]>([]),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(false),
    [filter, setFilter] = useState(""),
    [secret, setSecret] = useState(""),
    [usage, setUsage] = useState(""),
    [modal, setModal] = useState(false),
    [workspaceName, setWorkspaceName] = useState(""),
    [keyName, setKeyName] = useState(""),
    [scopeAsk, setScopeAsk] = useState(true),
    [scopeRead, setScopeRead] = useState(false),
    [scopeWrite, setScopeWrite] = useState(false),
    [memberEmail, setMemberEmail] = useState(""),
    [budget, setBudget] = useState("");
  const controller = useRef<AbortController | null>(null),
    fileRef = useRef<HTMLInputElement>(null),
    activeWid = useRef(wid);
  activeWid.current = wid;
  useEffect(() => {
    if (!modal) return;
    const previous = document.activeElement as HTMLElement;
    function trap(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setModal(false);
        return;
      }
      if (event.key !== "Tab") return;
      const controls = Array.from(
        document.querySelectorAll<HTMLElement>(
          ".modal button:not(:disabled), .modal input",
        ),
      );
      const first = controls[0],
        last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
    document.addEventListener("keydown", trap);
    return () => {
      document.removeEventListener("keydown", trap);
      previous?.focus();
    };
  }, [modal]);
  const workspace = me?.workspaces.find((w) => w.id === wid),
    admin = workspace?.role === "admin";
  async function api(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    if (me?.csrf) headers.set("X-CSRF-Token", me.csrf);
    if (init.body && !(init.body instanceof FormData))
      headers.set("Content-Type", "application/json");
    const r = await fetch("/api" + path, { ...init, headers });
    if (!r.ok) {
      if (r.status === 401) setMe(null);
      const body = await r.json().catch(() => ({ detail: "Request failed" }));
      throw new Error(
        typeof body.detail === "string"
          ? body.detail
          : "Please check the form values.",
      );
    }
    return r;
  }
  async function initialize() {
    try {
      const data = await (await api("/me")).json();
      setMe(data);
      setWid((w) => w || data.workspaces[0]?.id || "");
    } catch (e) {
      if ((e as Error).message !== "Sign in required")
        setError((e as Error).message);
    } finally {
      setBoot(false);
    }
  }
  useEffect(() => {
    void initialize();
  }, []);
  async function load() {
    if (!wid) return;
    const current = wid;
    setLoading(true);
    try {
      if (page === "Documents" || page === "Ask") {
        const data = await (await api(`/w/${wid}/documents`)).json();
        if (activeWid.current === current) setDocs(data);
      }
      if (page === "Activity" && admin) {
        const data = await (await api(`/w/${wid}/activity`)).json();
        if (activeWid.current === current) setEvents(data);
      }
      if (page === "Settings" && admin) {
        const c = await (await api(`/w/${wid}/settings`)).json();
        if (activeWid.current === current) {
          setConfig(c);
          setBudget(String(c.budget));
        }
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    setError("");
    setFilter("");
    void load();
  }, [wid, page]);
  useEffect(() => {
    if (!docs.some((d) => d.status === "queued")) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [docs, wid, page]);
  async function action(fn: () => Promise<void>) {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      if ((e as Error).name === "AbortError")
        setNotice(
          "Response stopped. Usage may include tokens already generated.",
        );
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function upload(file: File) {
    await action(async () => {
      const data = new FormData();
      data.append("file", file);
      await api(`/w/${wid}/documents`, { method: "POST", body: data });
      setNotice(
        "Document received. Processing will continue in the background.",
      );
      await load();
    });
  }
  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim() || busy) return;
    setAnswer("");
    setSources([]);
    setUsage("");
    await action(async () => {
      controller.current = new AbortController();
      const r = await api(`/w/${wid}/ask`, {
        method: "POST",
        body: JSON.stringify({ question }),
        signal: controller.current.signal,
      });
      const requestedWid = wid;
      const reader = r.body!.getReader(),
        decoder = new TextDecoder();
      let buffer = "";
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (activeWid.current !== requestedWid) return;
          buffer += decoder.decode(value, { stream: !done });
          let pos;
          while ((pos = buffer.indexOf("\n")) >= 0) {
            const line = buffer.slice(0, pos);
            buffer = buffer.slice(pos + 1);
            if (!line) continue;
            const data = JSON.parse(line);
            if (data.type === "delta") setAnswer((a) => a + data.text);
            if (data.type === "replace") setAnswer(data.text);
            if (data.type === "error") throw new Error(data.message);
            if (data.type === "sources") {
              setSources(data.sources);
              setUsage(
                `${data.tokens.toLocaleString()} tokens · ${data.usage_kind}`,
              );
            }
          }
          if (done) break;
        }
      } finally {
        reader.releaseLock();
      }
    });
  }
  function switchWorkspace(id: string) {
    controller.current?.abort();
    setWid(id);
    setAnswer("");
    setSources([]);
    setDocs([]);
    setConfig(null);
    setEvents([]);
    setSecret("");
    setNotice("");
    setPage("Ask");
  }
  const date = (s: string) =>
    new Date(s).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  if (boot)
    return (
      <div className="center">
        <LoaderCircle className="spin" />
        <p>Opening your workspace…</p>
      </div>
    );
  if (!me)
    return (
      <main className="login">
        <div className="login-card">
          <div className="brand">
            <ShieldCheck size={30} />
            <span>
              sentinel<span className="brand-dot">.</span>
            </span>
          </div>
          <span className="eyebrow">YOUR KNOWLEDGE. YOUR BOUNDARIES.</span>
          <h1>
            Answers grounded
            <br />
            in your documents.
          </h1>
          <p>
            A focused workspace for private document search, cited answers, and
            accountable AI access.
          </p>
          <a className="primary login-button" href="/api/auth/login">
            Sign in to your workspace <ArrowUpRight size={17} />
          </a>
          <div className="login-foot">
            <LockKeyhole size={14} /> Organization identity · Workspace
            isolation
          </div>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
        </div>
        <p className="login-caption">SENTINEL / SECURE AI WORKSPACE</p>
      </main>
    );
  return (
    <div className="app">
      <aside className="sidebar">
        <a href="/" className="brand">
          <ShieldCheck size={25} />
          <span>
            sentinel<span className="brand-dot">.</span>
          </span>
        </a>
        <label className="workspace-label" htmlFor="workspace">
          WORKSPACE
        </label>
        <div className="workspace-select">
          <span className="workspace-avatar">
            {workspace?.name.charAt(0).toUpperCase() || "S"}
          </span>
          <select
            id="workspace"
            value={wid}
            onChange={(e) => switchWorkspace(e.target.value)}
            aria-label="Choose workspace"
          >
            {!me.workspaces.length && (
              <option value="">Create a workspace</option>
            )}
            {me.workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </div>
        <button className="new-workspace" onClick={() => setModal(true)}>
          <Plus size={14} /> New workspace
        </button>
        <nav aria-label="Main navigation">
          {[
            { name: "Ask", icon: MessageSquare },
            { name: "Documents", icon: Files },
            { name: "Activity", icon: Activity },
            { name: "Settings", icon: Settings },
          ]
            .filter((x) => admin || !["Activity", "Settings"].includes(x.name))
            .map(({ name, icon: Icon }) => (
              <button
                key={name}
                className={page === name ? "nav-item selected" : "nav-item"}
                onClick={() => setPage(name)}
                aria-current={page === name ? "page" : undefined}
              >
                <Icon size={18} />
                {name}
                {name === "Documents" && (
                  <span className="count">{docs.length}</span>
                )}
              </button>
            ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="boundary">
            <ShieldCheck size={17} />
            <div>
              <strong>Workspace protected</strong>
              <p>Access checked on every request</p>
            </div>
          </div>
          <div className="profile">
            <div className="avatar">
              {me.email.charAt(0).toUpperCase() || "U"}
            </div>
            <div>
              <strong>{me.email || "Signed-in user"}</strong>
              <span>{workspace?.role || "Member"}</span>
            </div>
            <button
              className="icon-button"
              title="Sign out"
              onClick={() =>
                void action(async () => {
                  await api("/auth/logout", { method: "POST" });
                  setMe(null);
                })
              }
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div>
            Workspace <ChevronRight size={14} />
            <strong>{page}</strong>
          </div>
          <div className="topbar-actions">
            <button
              className="icon-button mobile-only"
              title="New workspace"
              onClick={() => setModal(true)}
            >
              <Plus size={16} />
            </button>
            <button
              className="icon-button mobile-only"
              title="Sign out"
              onClick={() =>
                void action(async () => {
                  await api("/auth/logout", { method: "POST" });
                  setMe(null);
                })
              }
            >
              <LogOut size={16} />
            </button>
            <span className="mode">
              <span className="status-dot" />
              {me.ai_mode === "mock" ? "Mock provider" : "AI provider enabled"}
            </span>
          </div>
        </header>
        <main className="content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                {page === "Ask"
                  ? "KNOWLEDGE, WITH CONTEXT"
                  : "WORKSPACE / " + page.toUpperCase()}
              </span>
              <h1>
                {page === "Ask"
                  ? "Ask your documents"
                  : page === "Documents"
                    ? "Your knowledge library"
                    : page === "Activity"
                      ? "Workspace activity"
                      : "Workspace settings"}
              </h1>
              <p>
                {page === "Ask"
                  ? "Clear answers. Traceable sources. Only what you can access."
                  : page === "Documents"
                    ? "The source material behind every answer."
                    : page === "Activity"
                      ? "A record of access and actions across your workspace."
                      : "Manage access, credentials, and gateway limits."}
              </p>
            </div>
            {page === "Documents" && (
              <button
                className="primary"
                disabled={busy || !wid}
                onClick={() => fileRef.current?.click()}
              >
                <Plus size={16} /> Upload document
              </button>
            )}
          </div>
          {error && (
            <div className="alert error" role="alert">
              {error}
              <button
                className="icon-button"
                aria-label="Dismiss error"
                onClick={() => setError("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {notice && (
            <div className="alert success" role="status">
              <Check size={16} />
              {notice}
              <button
                className="icon-button"
                aria-label="Dismiss notice"
                onClick={() => setNotice("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {!wid ? (
            <section className="empty panel">
              <Files size={32} />
              <h2>A home for your knowledge</h2>
              <p>
                Create a workspace to start adding documents and asking
                questions.
              </p>
              <button className="primary" onClick={() => setModal(true)}>
                <Plus size={16} /> Create workspace
              </button>
            </section>
          ) : (
            <>
              {page === "Ask" && (
                <>
                  <div className="context-line">
                    <span>
                      <LockKeyhole size={14} /> Scoped to{" "}
                      <strong>{workspace?.name}</strong>
                    </span>
                    <span>
                      {docs.filter((d) => d.status === "ready").length}{" "}
                      documents ready
                    </span>
                  </div>
                  <section className="panel ask-panel">
                    {!answer && !busy ? (
                      <div className="ask-empty">
                        <div className="ask-symbol">
                          <MessageSquare size={25} />
                        </div>
                        <h2>Start with a good question.</h2>
                        <p>
                          Find the details you need, with a source for every
                          answer.
                        </p>
                        <div className="suggestions">
                          {[
                            "What are the main points in these documents?",
                            "What policies are described in the documents?",
                          ].map((q) => (
                            <button key={q} onClick={() => setQuestion(q)}>
                              {q}
                              <ArrowUpRight size={15} />
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <div className="answer">
                        <div className="section-label">
                          <ShieldCheck size={16} />
                          {me.ai_mode === "mock"
                            ? "MOCK RESPONSE"
                            : "DOCUMENT ANSWER"}
                          {busy && <LoaderCircle size={15} className="spin" />}
                        </div>
                        <div className="answer-text" aria-live="polite">
                          {answer || "Searching authorized documents…"}
                        </div>
                        {sources.length > 0 && (
                          <div className="citations">
                            <h3>
                              Sources <span>{sources.length}</span>
                            </h3>
                            {sources.map((s) => (
                              <details key={s.id}>
                                <summary>
                                  <FileText size={15} />
                                  <span>
                                    [{s.number}] {s.name}
                                  </span>
                                  <ChevronRight size={14} />
                                </summary>
                                <p>{s.text}</p>
                              </details>
                            ))}
                          </div>
                        )}
                        {usage && <p className="usage-note">{usage}</p>}
                      </div>
                    )}
                    <form className="composer" onSubmit={ask}>
                      <label className="sr-only" htmlFor="question">
                        Your question
                      </label>
                      <textarea
                        id="question"
                        placeholder="Ask a question about your documents…"
                        maxLength={2000}
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        rows={2}
                        disabled={busy}
                      />
                      <div className="composer-bottom">
                        <span>
                          <LockKeyhole size={12} /> Workspace documents only
                        </span>
                        {busy ? (
                          <button
                            className="send"
                            type="button"
                            aria-label="Stop response"
                            onClick={() => controller.current?.abort()}
                          >
                            <Square size={15} />
                          </button>
                        ) : (
                          <button
                            className="send"
                            aria-label="Send question"
                            disabled={
                              !question.trim() ||
                              !docs.some((d) => d.status === "ready")
                            }
                          >
                            <ArrowUp size={18} />
                          </button>
                        )}
                      </div>
                    </form>
                  </section>
                  <div className="footnote">
                    <ShieldCheck size={14} />
                    {me.ai_mode === "mock"
                      ? "Mock mode uses deterministic matching excerpts. No external AI requests are made."
                      : "Answers may be inaccurate. Check the cited passages before relying on them."}
                  </div>
                </>
              )}
              {page === "Documents" && (
                <>
                  <input
                    ref={fileRef}
                    className="sr-only"
                    type="file"
                    accept=".pdf,.md,.txt"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void upload(f);
                      e.target.value = "";
                    }}
                  />
                  <button
                    className="upload-zone"
                    disabled={busy}
                    onClick={() => fileRef.current?.click()}
                  >
                    <span className="upload-icon">
                      {busy ? (
                        <LoaderCircle className="spin" size={20} />
                      ) : (
                        <Upload size={20} />
                      )}
                    </span>
                    <strong>
                      {busy
                        ? "Uploading document…"
                        : "Add a document to your workspace"}
                    </strong>
                    <span>PDF, Markdown, or plain text · Up to 2 MB</span>
                  </button>
                  <div className="list-toolbar">
                    <h2>
                      All documents <span>{docs.length}</span>
                    </h2>
                    <div className="search">
                      <Search size={15} />
                      <input
                        aria-label="Search documents"
                        placeholder="Find a document…"
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                      />
                    </div>
                  </div>
                  <section className="panel table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>DOCUMENT</th>
                          <th>STATUS</th>
                          <th>ADDED</th>
                          <th>
                            <span className="sr-only">Actions</span>
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {docs
                          .filter((d) =>
                            d.name.toLowerCase().includes(filter.toLowerCase()),
                          )
                          .map((d) => (
                            <tr key={d.id}>
                              <td>
                                <span className="file-cell">
                                  <FileText size={19} />
                                  <span>
                                    {d.name}
                                    {d.error && <small>{d.error}</small>}
                                  </span>
                                </span>
                              </td>
                              <td>
                                <span className={"badge " + d.status}>
                                  <span className="status-dot" />
                                  {d.status}
                                </span>
                              </td>
                              <td className="muted">{date(d.created_at)}</td>
                              <td>
                                <div className="row-actions">
                                  {d.status === "failed" && (
                                    <button
                                      className="text-button"
                                      disabled={busy}
                                      onClick={() =>
                                        void action(async () => {
                                          await api(
                                            `/w/${wid}/documents/${d.id}/retry`,
                                            { method: "POST" },
                                          );
                                          await load();
                                        })
                                      }
                                    >
                                      Retry
                                    </button>
                                  )}
                                  <button
                                    className="icon-button"
                                    title={"Delete " + d.name}
                                    disabled={busy}
                                    onClick={() => {
                                      if (
                                        confirm(
                                          `Delete “${d.name}” and its searchable content?`,
                                        )
                                      )
                                        void action(async () => {
                                          await api(
                                            `/w/${wid}/documents/${d.id}`,
                                            { method: "DELETE" },
                                          );
                                          await load();
                                        });
                                    }}
                                  >
                                    <Trash2 size={15} />
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                    {!docs.length && (
                      <div className="empty">
                        <FileText size={26} />
                        <h3>
                          {loading
                            ? "Loading documents…"
                            : "Your library is empty"}
                        </h3>
                        <p>Upload your first document to make it searchable.</p>
                      </div>
                    )}
                    {docs.length > 0 &&
                      !docs.some((d) =>
                        d.name.toLowerCase().includes(filter.toLowerCase()),
                      ) && (
                        <div className="empty">
                          No documents match your search.
                        </div>
                      )}
                  </section>
                </>
              )}
              {page === "Activity" && (
                <>
                  <div className="list-toolbar">
                    <h2>
                      Recent events <span>{events.length}</span>
                    </h2>
                    <div className="search">
                      <Search size={15} />
                      <input
                        aria-label="Filter events"
                        placeholder="Filter by action…"
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                      />
                    </div>
                  </div>
                  <section className="panel table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>ACTION</th>
                          <th>OUTCOME</th>
                          <th>TIME</th>
                          <th>REQUEST</th>
                        </tr>
                      </thead>
                      <tbody>
                        {events
                          .filter((e) => e.action.includes(filter))
                          .map((e) => (
                            <tr key={e.id}>
                              <td>
                                <strong>{e.action}</strong>
                                <small>
                                  Actor {e.actor.slice(0, 8)} · Resource{" "}
                                  {e.resource_id.slice(0, 8)}
                                </small>
                              </td>
                              <td>
                                <span
                                  className={
                                    "badge " +
                                    (e.outcome === "success"
                                      ? "ready"
                                      : "failed")
                                  }
                                >
                                  {e.outcome}
                                </span>
                              </td>
                              <td className="muted">{date(e.created_at)}</td>
                              <td>
                                <code title={e.request_id}>
                                  {e.request_id.slice(0, 8)}
                                </code>
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                    {!events.length && (
                      <div className="empty">
                        <Activity size={26} />
                        <h3>
                          {loading ? "Loading activity…" : "No events yet"}
                        </h3>
                      </div>
                    )}
                  </section>
                  <p className="footnote">
                    Showing up to 200 recent events. Prompts and document
                    contents are excluded.
                  </p>
                </>
              )}
              {page === "Settings" && (
                <div className="settings-grid">
                  <section className="panel setting">
                    <div className="setting-title">
                      <Activity size={18} />
                      <h2>Gateway usage</h2>
                    </div>
                    <p>
                      Lifetime chat-token allowance for this workspace.
                      Embedding usage is not included.
                    </p>
                    <div className="usage-value">
                      {config?.used.toLocaleString() || "0"}
                      <span>
                        {" "}
                        / {config?.budget.toLocaleString() || "0"} tokens
                      </span>
                    </div>
                    <progress
                      max={config?.budget || 1}
                      value={config?.used || 0}
                    />
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void action(async () => {
                          await api(`/w/${wid}/budget`, {
                            method: "PATCH",
                            body: JSON.stringify({ budget: Number(budget) }),
                          });
                          setNotice("Budget updated.");
                          await load();
                        });
                      }}
                    >
                      <label htmlFor="budget">Token budget</label>
                      <div className="inline-form">
                        <input
                          id="budget"
                          type="number"
                          min="0"
                          max="100000000"
                          required
                          value={budget}
                          onChange={(e) => setBudget(e.target.value)}
                        />
                        <button className="secondary" disabled={busy}>
                          Save limit
                        </button>
                      </div>
                    </form>
                    <p className="micro">
                      Provider-reported usage when available. Uncertain failures
                      retain a conservative reservation.
                    </p>
                  </section>
                  <section className="panel setting">
                    <div className="setting-title">
                      <KeyRound size={18} />
                      <h2>API keys</h2>
                    </div>
                    <p>Keys are workspace-scoped and expire after 30 days.</p>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void action(async () => {
                          const scopes = [
                            ...(scopeAsk ? ["ask"] : []),
                            ...(scopeRead ? ["read"] : []),
                            ...(scopeWrite ? ["write"] : []),
                          ];
                          const data = await (
                            await api(`/w/${wid}/keys`, {
                              method: "POST",
                              body: JSON.stringify({
                                name: keyName,
                                scopes,
                                days: 30,
                              }),
                            })
                          ).json();
                          setSecret(data.secret);
                          setKeyName("");
                          await load();
                        });
                      }}
                    >
                      <label htmlFor="keyname">Key name</label>
                      <div className="inline-form">
                        <input
                          id="keyname"
                          required
                          maxLength={100}
                          placeholder="e.g. Internal integration"
                          value={keyName}
                          onChange={(e) => setKeyName(e.target.value)}
                        />
                        <button
                          className="secondary"
                          disabled={
                            busy || !(scopeAsk || scopeRead || scopeWrite)
                          }
                        >
                          Create
                        </button>
                      </div>
                      <div className="scopes">
                        {[
                          ["Ask", scopeAsk, setScopeAsk],
                          ["Read", scopeRead, setScopeRead],
                          ["Write", scopeWrite, setScopeWrite],
                        ].map(([name, checked, setter]) => (
                          <label key={name as string}>
                            <input
                              type="checkbox"
                              checked={checked as boolean}
                              onChange={(e) =>
                                (
                                  setter as React.Dispatch<
                                    React.SetStateAction<boolean>
                                  >
                                )(e.target.checked)
                              }
                            />
                            {name as string}
                          </label>
                        ))}
                      </div>
                    </form>
                    {secret && (
                      <div className="secret">
                        <strong>Copy now. This key is shown only once.</strong>
                        <code>{secret}</code>
                        <button
                          className="text-button"
                          onClick={() => {
                            setSecret("");
                          }}
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                    {config?.keys.map((k) => (
                      <div className="key-row" key={k.id}>
                        <div>
                          <strong>{k.name}</strong>
                          <small>
                            {k.scopes.join(", ")} ·{" "}
                            {k.revoked
                              ? "Revoked"
                              : "Expires " + date(k.expires_at)}
                          </small>
                        </div>
                        {!k.revoked && (
                          <button
                            className="text-button danger"
                            disabled={busy}
                            onClick={() =>
                              void action(async () => {
                                await api(`/w/${wid}/keys/${k.id}`, {
                                  method: "DELETE",
                                });
                                await load();
                              })
                            }
                          >
                            Revoke
                          </button>
                        )}
                      </div>
                    ))}
                  </section>
                  <section className="panel setting full">
                    <div className="setting-title">
                      <ShieldCheck size={18} />
                      <h2>Workspace members</h2>
                    </div>
                    <p>Add people who have already signed in to Sentinel.</p>
                    <form
                      className="inline-form"
                      onSubmit={(e) => {
                        e.preventDefault();
                        void action(async () => {
                          await api(`/w/${wid}/members`, {
                            method: "POST",
                            body: JSON.stringify({
                              email: memberEmail,
                              role: "member",
                            }),
                          });
                          setMemberEmail("");
                          setNotice("Member added.");
                          await load();
                        });
                      }}
                    >
                      <label className="sr-only" htmlFor="member">
                        Member email
                      </label>
                      <input
                        id="member"
                        type="email"
                        required
                        placeholder="colleague@company.com"
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                      />
                      <button className="secondary" disabled={busy}>
                        Add member
                      </button>
                    </form>
                    {config?.members.map((m) => (
                      <div className="key-row" key={m.id}>
                        <strong>{m.email}</strong>
                        <span className="badge">{m.role}</span>
                      </div>
                    ))}
                  </section>
                </div>
              )}
            </>
          )}
        </main>
        <footer className="footer">
          <span>SENTINEL</span>
          <span>Private knowledge. Accountable access.</span>
          <span>v0.1</span>
        </footer>
      </div>
      {modal && (
        <div className="modal-backdrop">
          <section
            className="modal panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="modal-title"
          >
            <button
              className="icon-button close"
              aria-label="Close dialog"
              onClick={() => setModal(false)}
            >
              <X size={18} />
            </button>
            <h2 id="modal-title">Create a workspace</h2>
            <p>A separate boundary for documents, members, and AI usage.</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void action(async () => {
                  const data = await (
                    await api("/workspaces", {
                      method: "POST",
                      body: JSON.stringify({ name: workspaceName }),
                    })
                  ).json();
                  await initialize();
                  switchWorkspace(data.id);
                  setWorkspaceName("");
                  setModal(false);
                });
              }}
            >
              <label htmlFor="workspace-name">Workspace name</label>
              <input
                id="workspace-name"
                autoFocus
                required
                maxLength={100}
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="e.g. Engineering"
              />
              <button className="primary" disabled={busy}>
                Create workspace <ArrowUpRight size={16} />
              </button>
            </form>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
