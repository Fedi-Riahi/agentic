// Reads the backend's Server-Sent Events from a POST request.
export async function streamChat(prompt, onToken) {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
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
