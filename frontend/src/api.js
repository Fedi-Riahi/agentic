const auth = () => {
  const token = localStorage.getItem("token");
  return token ? { Authorization: `Bearer ${token}` } : {};
};

export async function api(path, body) {
  const response = await fetch(`/api${path}`, {
    method: body ? "POST" : "GET",
    headers: body instanceof FormData ? auth() : { "Content-Type": "application/json", ...auth() },
    body: body instanceof FormData ? body : body && JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : null;
    throw new Error(detail ?? `Request failed (${response.status})`);
  }
  return data;
}

// Reads the backend's Server-Sent Events from a POST request.
// onData returns true when the stream is complete.
export async function streamEvents(path, body, onData) {
  const response = await fetch(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth() },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail ?? `Request failed (${response.status})`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) throw new Error("The reply was cut off");
    const events = (buffer + value).split("\n\n");
    buffer = events.pop();
    for (const raw of events) {
      const data = JSON.parse(raw.replace(/^data: /, ""));
      if (data.error) throw new Error(data.error);
      if (onData(data)) return;
    }
  }
}

export const streamChat = (prompt, onToken) =>
  streamEvents("/chat/stream", { prompt }, (data) => {
    if (data.done) return true;
    onToken(data.token);
  });
