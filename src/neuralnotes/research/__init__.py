"""Workspace-scoped tools shared by research workflows and MCP clients."""

from neuralnotes.research.graph import (
    EvidenceAssessment,
    ResearchState,
    build_research_graph,
)
from neuralnotes.research.ollama import OllamaResearchCallbacks
from neuralnotes.research.tools import ResearchSearchHit, read_passage, search_notes

__all__ = [
    "EvidenceAssessment",
    "OllamaResearchCallbacks",
    "ResearchSearchHit",
    "ResearchState",
    "build_research_graph",
    "read_passage",
    "search_notes",
]
