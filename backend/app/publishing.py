"""Ticket publication: preview, human approval (interrupt), then GitHub Issues over MCP."""
import logging
import os
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

URL = "https://api.githubcopilot.com/mcp/"


def tickets(items: list[dict], already: set[str]) -> list[dict]:
    """Approved, unpublished items only. Subtasks go into their story as a checklist."""
    result = []
    for i in items:
        if i["status"] != "approved" or i["type"] in ("epic", "subtask") or i["id"] in already:
            continue
        lines = [f"Requirements: {', '.join(i['requirements']) or 'assumption'}",
                 f"Sections: {'; '.join(i['sections'])}"]
        if i["criteria"]:
            lines += ["", "## Acceptance criteria", *(f"- {c}" for c in i["criteria"])]
        subtasks = [s["title"] for s in items
                    if s["parent"] == i["id"] and s["status"] != "rejected"]
        if subtasks:
            lines += ["", "## Subtasks", *(f"- [ ] {t}" for t in subtasks)]
        # A zero-width space stops generated text from notifying GitHub users.
        clean = lambda text: text.replace("@", "@\u200b")
        result.append({"item": i["id"], "title": clean(i["title"])[:250],
                       "body": clean("\n".join(lines)), "labels": [i["type"]]})
    return result


async def publish_to_github(batch: list[dict]) -> list[dict]:
    owner, repo = os.environ["GITHUB_REPO"].split("/", 1)
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
    results = []
    async with create_mcp_http_client(headers=headers) as http:
        async with streamable_http_client(URL, http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                if "issue_write" not in names:
                    raise RuntimeError("The MCP server has no issue_write tool")
                for ticket in batch:
                    # One failure must not hide the tickets already created.
                    try:
                        reply = await session.call_tool("issue_write", {
                            "method": "create", "owner": owner, "repo": repo,
                            "title": ticket["title"], "body": ticket["body"],
                            "labels": ticket["labels"],
                        })
                        failed = getattr(reply, "is_error", getattr(reply, "isError", False))
                        detail = " ".join(getattr(c, "text", "") for c in reply.content)
                        results.append({"item": ticket["item"], "ok": not failed,
                                        "detail": detail[:500]})
                    except Exception:
                        logging.exception("issue_write failed")
                        results.append({"item": ticket["item"], "ok": False,
                                        "detail": "Unknown outcome: check GitHub"})
    return results


class State(TypedDict, total=False):
    tickets: list[dict]
    approved: bool
    results: list[dict]


def build_publish_graph(checkpointer, publisher=None):
    def approval(state: State) -> dict:
        return {"approved": interrupt(state["tickets"]) is True}

    async def publish(state: State) -> dict:
        return {"results": await (publisher or publish_to_github)(state["tickets"])}

    builder = StateGraph(State)
    builder.add_node("approval", approval)
    builder.add_node("publish", publish)
    builder.add_edge(START, "approval")
    builder.add_conditional_edges(
        "approval", lambda s: "publish" if s["approved"] else END, ["publish", END]
    )
    builder.add_edge("publish", END)
    return builder.compile(checkpointer=checkpointer)
