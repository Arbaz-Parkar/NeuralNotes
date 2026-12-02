"""MCP server exposing workspace-scoped NeuralNotes retrieval tools."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from neuralnotes.database import (
    create_database_engine,
    create_database_session_factory,
)
from neuralnotes.research.tools import read_passage, search_notes
from neuralnotes.settings import Settings


@dataclass(frozen=True)
class ResearchMCPContext:
    """Resources shared by MCP tool calls for the lifetime of the server."""

    engine: Engine
    session_factory: sessionmaker[Session]


@asynccontextmanager
async def _server_lifespan(_server: MCPServer) -> AsyncIterator[ResearchMCPContext]:
    engine = create_database_engine(Settings())
    try:
        yield ResearchMCPContext(
            engine=engine,
            session_factory=create_database_session_factory(engine),
        )
    finally:
        engine.dispose()


mcp = MCPServer("NeuralNotes", lifespan=_server_lifespan)


@mcp.tool()
def search_workspace_notes(
    workspace_id: str,
    query: str,
    ctx: Context,
    top_k: int = 5,
) -> list[dict[str, object]]:
    """Search notes in one workspace and return ranked passages with citations."""
    workspace = _parse_workspace_id(workspace_id)
    with _session_factory(ctx).begin() as session:
        hits = search_notes(session, workspace, query, top_k=top_k)
    return [hit.model_dump(mode="json") for hit in hits]


@mcp.tool()
def read_workspace_passage(
    workspace_id: str,
    chunk_id: str,
    ctx: Context,
) -> dict[str, object] | None:
    """Read a passage only if its chunk belongs to the requested workspace."""
    workspace = _parse_workspace_id(workspace_id)
    with _session_factory(ctx).begin() as session:
        passage = read_passage(session, workspace, chunk_id)
    return passage.model_dump(mode="json") if passage is not None else None


def _parse_workspace_id(value: str) -> UUID:
    try:
        return UUID(value)
    except (AttributeError, ValueError) as exc:
        raise ValueError("workspace_id must be a valid UUID.") from exc


def _session_factory(ctx: Context) -> sessionmaker[Session]:
    app_context = cast(ResearchMCPContext, ctx.request_context.lifespan_context)
    return app_context.session_factory


if __name__ == "__main__":
    mcp.run()
