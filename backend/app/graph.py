"""Minimal one-node LangGraph workflow."""
import os
from typing import TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    prompt: str
    answer: str


def default_llm() -> BaseChatModel:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,
    )


def build_graph(llm: BaseChatModel):
    def call_model(state: State) -> dict:
        return {"answer": llm.invoke(state["prompt"]).text}

    builder = StateGraph(State)
    builder.add_node("call_model", call_model)
    builder.add_edge(START, "call_model")
    builder.add_edge("call_model", END)
    return builder.compile()
