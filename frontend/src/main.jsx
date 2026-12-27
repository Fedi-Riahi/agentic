import { useState } from "react";
import { createRoot } from "react-dom/client";
import { streamChat } from "./api.js";
import "./style.css";

function App() {
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);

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
      await streamChat(prompt, (token) => update((last) => ({ ...last, text: last.text + token })));
    } catch (error) {
      update((last) => ({ ...last, error: `${error.message}. Check the backend logs, then send again.` }));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Spec to backlog</h1>
      <section aria-live="polite">
        {messages.length === 0 && <p className="empty">Send a message to check that the local model answers.</p>}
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
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
