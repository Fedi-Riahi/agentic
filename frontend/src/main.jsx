import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, streamChat, streamEvents } from "./api.js";
import "./style.css";

function Feedback({ projectId, target, id }) {
  const [comment, setComment] = useState("");
  const [status, setStatus] = useState("");
  const rate = (rating) =>
    api(`/projects/${projectId}/feedback`, { target, target_id: id, rating, comment })
      .then(() => setStatus("Feedback saved"), (e) => setStatus(e.message));
  return (
    <nav>
      <input aria-label="Feedback comment" placeholder="Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
      <button type="button" aria-label="Good result" onClick={() => rate(1)}>👍</button>
      <button type="button" aria-label="Bad result" onClick={() => rate(-1)}>👎</button>
      <span role="status">{status}</span>
    </nav>
  );
}

function Threads({ projectId }) {
  const base = `/projects/${projectId}/threads`;
  const [threads, setThreads] = useState([]);
  const [current, setCurrent] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api(base).then(setThreads).catch((e) => setError(e.message));
  }, [base]);

  async function create() {
    try {
      const thread = await api(base, { name: `Chat ${threads.length + 1}` });
      setThreads((all) => [...all, thread]);
      setCurrent(thread.id);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div>
      <nav>
        {threads.map((t) => <button key={t.id} onClick={() => setCurrent(t.id)} aria-pressed={t.id === current}>{t.name}</button>)}
        <button onClick={create}>New chat</button>
      </nav>
      {error && <p role="alert">{error}</p>}
      {current && <Chat key={current} url={`${base}/${current}`} />}
      {current && <Feedback key={`f-${current}`} projectId={projectId} target="chat" id={current} />}
    </div>
  );
}

function Chat({ url }) {
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    api(`${url}/messages`).then(setMessages).catch(() => {}).finally(() => setBusy(false));
  }, [url]);

  async function send(event) {
    event.preventDefault();
    const prompt = draft.trim();
    if (!prompt || busy) return;
    setDraft("");
    setBusy(true);
    setMessages((m) => [...m, { role: "You", text: prompt }, { role: "Assistant", text: "" }]);
    const update = (change) =>
      setMessages((m) => [...m.slice(0, -1), change(m[m.length - 1])]);
    try {
      await streamChat(`${url}/chat`, prompt, (token) => update((last) => ({ ...last, text: last.text + token })));
    } catch (error) {
      update((last) => ({ ...last, error: `${error.message}. Check the backend logs, then send again.` }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section aria-live="polite">
        {messages.length === 0 && <p className="empty">Send a message to start this chat.</p>}
        {messages.map((message, i) => (
          <article key={i} className={message.role}>
            <h2>{message.role}</h2>
            <p>{message.text || (busy && i === messages.length - 1 ? "Thinking…" : "")}</p>
            {message.error && <p role="alert">{message.error}</p>}
          </article>
        ))}
      </section>
      <form onSubmit={send}>
        <textarea
          aria-label="Message"
          rows="3"
          maxLength={4000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send(e)}
        />
        <button disabled={busy || !draft.trim()}>Send</button>
      </form>
    </>
  );
}

function Analysis({ path }) {
  const base = path.replace(/\/analyse$/, "");
  const [stage, setStage] = useState("");
  const [data, setData] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api(`${base}/pending`).then(setData).catch((e) => setStage(e.message));
  }, [base]);

  async function run(url, body) {
    setBusy(true);
    try {
      await streamEvents(url, body, (event) => {
        if (event.stage) setStage(event.stage);
        if (!event.result) return false;
        setData(event);
        setStage("");
        return true;
      });
    } catch (e) {
      setStage(e.message);
    }
    setBusy(false);
  }

  function submit(event) {
    event.preventDefault();
    const answers = [...new FormData(event.target).values()];
    run(`${base}/analyses/${data.pending.run_id}/answers`, { answers });
  }

  return (
    <div>
      <button onClick={() => run(path)} disabled={busy}>Analyse this document</button>
      <p role="status">{stage}</p>
      {data.result && <Feedback projectId={path.split("/")[2]} target="analysis" id={path.split("/")[4]} />}
      {data.pending && (
        <form className="stack" onSubmit={submit}>
          {data.pending.questions.map((q, i) => (
            <label key={data.pending.run_id + i}>Q{i + 1}. {q} <input name={`a${i}`} maxLength={1000} /></label>
          ))}
          <button disabled={busy}>Send answers</button>
        </form>
      )}
      {data.result && Object.entries(data.result).map(([name, items]) => (
        <details key={name} open={items.length > 0}>
          <summary>{name.replaceAll("_", " ")} ({items.length})</summary>
          <ul>
            {items.map((item, i) => (
              <li key={i}>{typeof item === "string" ? item : `${item.id}: ${item.text} [${item.section}]`}</li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

function Item({ item, items, onChange }) {
  const [editing, setEditing] = useState(false);

  async function save(event) {
    event.preventDefault();
    const form = new FormData(event.target);
    const change = { title: form.get("title") };
    if (item.criteria.length) change.criteria = form.get("criteria").split("\n").filter(Boolean);
    if (await onChange(item.id, change)) setEditing(false);
  }

  return (
    <li>
      {editing ? (
        <form className="stack wide" onSubmit={save}>
          <textarea name="title" aria-label="Title" defaultValue={item.title} />
          {item.criteria.length > 0 && <textarea name="criteria" aria-label="Acceptance criteria, one per line" rows="5" defaultValue={item.criteria.join("\n")} />}
          <button>Save changes</button>
        </form>
      ) : (
        <>
          <p><strong>{item.id}</strong> {item.title} ({item.status})</p>
          <small>{item.requirements.join(", ")} {item.sections.join("; ")}</small>
          <ul>{item.criteria.map((c, i) => <li key={i}>{c}</li>)}</ul>
        </>
      )}
      <nav>
        <button onClick={() => onChange(item.id, { status: "approved" })}>Approve</button>
        <button onClick={() => onChange(item.id, { status: "rejected" })}>Reject</button>
        <button onClick={() => setEditing(!editing)}>{editing ? "Cancel" : "Edit"}</button>
      </nav>
      <ul>
        {items.filter((i) => i.parent === item.id).map((i) => (
          <Item key={i.id} item={i} items={items} onChange={onChange} />
        ))}
      </ul>
    </li>
  );
}

function Backlog({ path }) {
  const url = path.replace(/analyse$/, "backlog");
  const [backlog, setBacklog] = useState({});
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api(url).then(setBacklog).catch((e) => setStatus(e.message));
  }, [url]);

  async function generate() {
    setBusy(true);
    try {
      await streamEvents(url, null, (event) => {
        if (event.stage) setStatus(event.stage);
        if (!event.backlog) return false;
        setBacklog(event.backlog);
        setStatus("");
        return true;
      });
    } catch (e) {
      setStatus(e.message);
    }
    setBusy(false);
  }

  async function change(id, edit) {
    try {
      setBacklog(await api(`${url}/items/${id}`, { version: backlog.version, ...edit }));
      setStatus("");
      return true;
    } catch (e) {
      setStatus(e.message);
      return false;
    }
  }

  return (
    <div>
      <button onClick={generate} disabled={busy}>Generate backlog</button>
      <p role="status">{status}</p>
      {backlog.items && (
        <>
          <Feedback projectId={path.split("/")[2]} target="backlog" id={`${path.split("/")[4]}:v${backlog.version}`} />
          <p>Version {backlog.version}. Guidelines used: {backlog.guidelines_used.join(", ")}</p>
          <ul>
            {backlog.items.filter((i) => !i.parent).map((i) => (
              <Item key={i.id} item={i} items={backlog.items} onChange={change} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function Publish({ path }) {
  const url = path.replace(/analyse$/, "publications");
  const [preview, setPreview] = useState(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(target, body, done) {
    setBusy(true);
    setStatus("Working…");
    try {
      done(await api(target, body));
    } catch (e) {
      setStatus(e.message);
      setPreview(null);
    }
    setBusy(false);
  }

  const open = () => send(url, {}, (data) => { setPreview(data); setStatus(""); });
  const decide = (approved) =>
    send(`${url}/${preview.id}`, { approved }, (data) => {
      setPreview(null);
      const results = data.results.map((r) => `${r.item}: ${r.ok ? "created" : "failed"} ${r.detail}`);
      setStatus(approved ? results.join("\n") : "Cancelled. Nothing was published.");
    });

  return (
    <div>
      <button onClick={open} disabled={busy}>Preview tickets</button>
      <p role="status" style={{ whiteSpace: "pre-wrap" }}>{status}</p>
      {preview && (
        <>
          <p>{preview.tickets.length} issues will be created in {preview.repo}.</p>
          {preview.tickets.map((t) => (
            <details key={t.item}><summary>{t.title}</summary><pre>{t.body}</pre></details>
          ))}
          <nav>
            <button onClick={() => decide(true)} disabled={busy}>Publish to GitHub</button>
            <button onClick={() => decide(false)} disabled={busy}>Cancel</button>
          </nav>
        </>
      )}
    </div>
  );
}

function Documents({ projectId }) {
  const [documents, setDocuments] = useState([]);
  const [chunks, setChunks] = useState([]);
  const [status, setStatus] = useState("");
  const [current, setCurrent] = useState("");
  const base = `/projects/${projectId}/documents`;
  const fail = (e) => setStatus(e.message);
  const show = (id) => (setCurrent(id), api(`${base}/${id}/chunks`).then(setChunks).catch(fail));

  useEffect(() => {
    api(base).then(setDocuments).catch(fail);
  }, [base]);

  async function upload(event) {
    const input = event.target;
    if (!input.files[0]) return;
    const body = new FormData();
    body.append("file", input.files[0]);
    setStatus("Reading the file…");
    try {
      const document = await api(base, body);
      setDocuments((all) => [...all, document]);
      setStatus("");
      await show(document.id);
    } catch (e) {
      fail(e);
    }
    input.value = "";
  }

  return (
    <div>
      <label>Upload a specification (PDF, DOCX or Markdown) <input type="file" accept=".pdf,.docx,.md,.markdown" onChange={upload} /></label>
      {status && <p role="status">{status}</p>}
      <nav>{documents.map((d) => <button key={d.id} onClick={() => show(d.id)}>{d.name}</button>)}</nav>
      {current && <Analysis key={current} path={`${base}/${current}/analyse`} />}
      {current && <Backlog key={`backlog-${current}`} path={`${base}/${current}/analyse`} />}
      {current && <Publish key={`publish-${current}`} path={`${base}/${current}/analyse`} />}
      {chunks.map((c, i) => (
        <details key={i}>
          <summary>{c.section}</summary>
          <pre>{c.text}</pre>
        </details>
      ))}
    </div>
  );
}

function Search({ projectId }) {
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    const q = new FormData(event.target).get("q");
    setError("");
    try {
      setResults(await api(`/projects/${projectId}/search?q=${encodeURIComponent(q)}`));
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div>
      <nav>
        <form onSubmit={submit}>
          <input name="q" aria-label="Search" placeholder="Search spec and guidelines" required />
          <button>Search</button>
        </form>
      </nav>
      {error && <p role="alert">{error}</p>}
      {results && Object.entries(results).map(([kind, hits]) =>
        hits.map((h, i) => (
          <details key={kind + i}>
            <summary>{kind}: {h.title} ({h.source})</summary>
            <pre>{h.text}</pre>
          </details>
        )))}
    </div>
  );
}

function SignIn({ onToken }) {
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    const action = event.nativeEvent.submitter.value;
    const body = Object.fromEntries(new FormData(event.target));
    try {
      onToken((await api(`/auth/${action}`, body)).token);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>Email <input name="email" type="email" required /></label>
      <label>Password (8 characters or more)
        <input name="password" type="password" minLength={8} required />
      </label>
      {error && <p role="alert">{error}</p>}
      <button value="login">Sign in</button>
      <button value="register">Create account</button>
    </form>
  );
}

function Projects({ onSignOut }) {
  const [projects, setProjects] = useState([]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api("/projects").then(setProjects).catch((e) => setError(e.message));
  }, []);

  async function create(event) {
    event.preventDefault();
    const form = event.target;
    try {
      const project = await api("/projects", { name: form.elements.name.value.trim() });
      setProjects((all) => [...all, project]);
      setSelected(project.id);
      form.reset();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <>
      <nav>
        <select aria-label="Project" value={selected} onChange={(e) => setSelected(e.target.value)}>
          <option value="">Choose a project</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <form onSubmit={create}>
          <input name="name" aria-label="New project name" placeholder="New project name" required maxLength={120} />
          <button>Create project</button>
        </form>
        <button onClick={onSignOut}>Sign out</button>
      </nav>
      {error && <p role="alert">{error}. Sign out and sign in again if this persists.</p>}
      {selected ? <div key={selected}><Documents projectId={selected} /><Search projectId={selected} /><Threads projectId={selected} /></div> : <p className="empty">Choose or create a project to start.</p>}
    </>
  );
}

function App() {
  const [token, setToken] = useState(() => localStorage.getItem("token"));
  function save(value) {
    if (value) localStorage.setItem("token", value);
    else localStorage.removeItem("token");
    setToken(value);
  }
  return (
    <main>
      <h1>Spec to backlog</h1>
      {token ? <Projects onSignOut={() => save(null)} /> : <SignIn onToken={save} />}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
