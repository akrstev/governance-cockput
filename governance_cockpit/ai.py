"""AI adapter: an LLM judge and an embedding model, backed by Databricks Foundation Model APIs."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol

from .settings import Settings


@dataclass
class JudgeRequest:
    kind: str                      # "description" or "distinctness"
    subject_id: str                # asset ID, or "id_a|id_b" for a pair
    instructions: str              # system prompt
    content: str                   # user prompt
    criteria: list[str] = field(default_factory=list)


class AI(Protocol):
    model: str

    def judge(self, request: JudgeRequest) -> dict: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_json_reply(text: str) -> dict:
    """Models sometimes wrap JSON in prose or code fences; take the outermost object."""
    match = _JSON_RE.search(text or "")
    if not match:
        raise ValueError(f"Model reply contained no JSON object: {text[:200]!r}")
    return json.loads(match.group(0))


class DatabricksAI:
    """Calls Foundation Model API serving endpoints through their OpenAI-compatible interface."""

    def __init__(self, settings: Settings):
        from databricks.sdk import WorkspaceClient

        self.model = settings.judge_model
        self.embedding_model = settings.embedding_model
        self._client = WorkspaceClient().serving_endpoints.get_open_ai_client()

    def judge(self, request: JudgeRequest) -> dict:
        last_error: Exception | None = None
        for _ in range(3):
            reply = self._client.chat.completions.create(
                model=self.model,
                temperature=0,
                max_tokens=1500,
                messages=[
                    {"role": "system", "content": request.instructions},
                    {"role": "user", "content": request.content},
                ],
            )
            try:
                return parse_json_reply(reply.choices[0].message.content or "")
            except ValueError as e:
                last_error = e
        raise RuntimeError(f"Judge model gave no usable answer for {request.subject_id}: {last_error}")

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 16):
            reply = self._client.embeddings.create(model=self.embedding_model, input=texts[i:i + 16])
            vectors += [d.embedding for d in reply.data]
        return vectors
