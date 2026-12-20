"""Local LangGraph execution. No hosted graph service or third-party tracing."""

import asyncio
import ipaddress
import socket
from typing import TypedDict
from urllib.parse import urlsplit

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.errors import NodeCancelledError
from langsmith import tracing_context
from openai import AsyncOpenAI, DefaultAsyncHttpx2Client

from .config import settings
from .model_connections import ModelFields


class RuntimeFailure(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


async def azure_stream(connection, messages, configuration):
    cfg = settings()
    if not cfg.playground_enabled:
        raise RuntimeFailure("execution_disabled")
    endpoint = ModelFields.azure_origin(connection["endpoint"])
    host = urlsplit(endpoint).hostname
    addresses = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(info[4][0]).is_global for info in addresses):
        raise RuntimeFailure("unsafe_destination")
    key = cfg.model_credential_bindings.get(connection["workspaceId"], {}).get(
        connection["credentialReference"]
    )
    if not key or not key.get_secret_value().strip():
        raise RuntimeFailure("credentials_missing")
    # Dedicated client: no proxy inheritance or redirected credential-bearing requests.
    async with AsyncOpenAI(
        api_key=key.get_secret_value(),
        base_url=endpoint + "/openai/v1/",
        max_retries=0,
        timeout=cfg.playground_timeout_seconds,
        http_client=DefaultAsyncHttpx2Client(follow_redirects=False, trust_env=False),
    ) as client:
        stream = await client.chat.completions.create(
            model=connection["deployment"],
            messages=messages,
            stream=True,
            stream_options={"include_usage": True},
            max_completion_tokens=min(configuration["max_output_tokens"], cfg.playground_max_output_tokens),
            temperature=configuration["temperature"],
        )
        async with stream:
            async for chunk in stream:
                if chunk.usage:
                    yield {
                        "usage": {
                            "inputTokens": chunk.usage.prompt_tokens,
                            "outputTokens": chunk.usage.completion_tokens,
                            "totalTokens": chunk.usage.total_tokens,
                        }
                    }
                for choice in chunk.choices:
                    if choice.finish_reason == "content_filter":
                        raise RuntimeFailure("content_filtered")
                    if choice.delta.content:
                        yield {"delta": choice.delta.content}
                    if choice.finish_reason == "length":
                        yield {"truncated": True}


class State(TypedDict):
    messages: list[dict]
    done: bool


async def graph_stream(connection, messages, configuration):
    async def model_node(state):
        writer = get_stream_writer()
        async for event in azure_stream(connection, state["messages"], configuration):
            writer(event)
        return {"done": True}

    graph = (
        StateGraph(State)
        .add_node("model", model_node)
        .add_edge(START, "model")
        .add_edge("model", END)
        .compile()
    )
    # Even ambient LANGSMITH_TRACING settings must not export prompts or responses.
    with tracing_context(enabled=False):
        try:
            async for event in graph.astream(
                {"messages": messages, "done": False}, stream_mode="custom", version="v2"
            ):
                yield event["data"]
        except NodeCancelledError:
            raise asyncio.CancelledError() from None
