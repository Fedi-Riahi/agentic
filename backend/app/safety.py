"""Best-effort prompt-injection filter. It lowers risk; it cannot remove it."""
import re

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
SUSPICIOUS = re.compile(
    r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|prior|above|earlier)\b.{0,20}\binstructions?\b"
    r"|\b(AI|LLM) (assistant|model|agent|tool)s?\s*[:,]"
    r"|\b(note|instructions?) (to|for) (the )?(AI|LLM|assistant)\b"
    r"|\bsystem prompt\b",
    re.I,
)


def clean(spec: str) -> tuple[str, list[str]]:
    """Return the text to send to the model, and what was removed."""
    warnings = [f"Hidden comment removed: {c[:200]}" for c in COMMENT.findall(spec)]
    kept = []
    for line in COMMENT.sub("", spec).splitlines():
        if SUSPICIOUS.search(line):
            warnings.append(f"Possible instruction to AI removed: {line.strip()[:200]}")
        else:
            kept.append(line)
    return "\n".join(kept), warnings
