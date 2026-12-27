// Reads the backend's Server-Sent Events from a POST request.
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

export async function streamChat(prompt, onToken) {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth() },
    body: JSON.stringify({ prompt }),
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) throw new Error("The reply was cut off");
    const events = (buffer + value).split("\n\n");
    buffer = events.pop();
    for (const raw of events) {
      const data = JSON.parse(raw.replace(/^data: /, ""));
      if (data.done) return;
      if (data.error) throw new Error(data.error);
      onToken(data.token);
    }
  }
}
