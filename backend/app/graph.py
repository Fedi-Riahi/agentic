"""Chat workflow. The checkpointer keeps each thread's messages."""
import os

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph


def default_llm() -> BaseChatModel:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def build_graph(llm: BaseChatModel, checkpointer=None):
    def call_model(state: MessagesState) -> dict:
        return {"messages": [llm.invoke(state["messages"][-10:])]}

    builder = StateGraph(MessagesState)
    builder.add_node("call_model", call_model)
    builder.add_edge(START, "call_model")
    builder.add_edge("call_model", END)
    return builder.compile(checkpointer=checkpointer)
