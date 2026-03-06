# graph.py — retained for backward compatibility
# The LangGraph StateGraph has been replaced by a simple async pipeline.
# Use src.pipeline.run_pipeline directly.
from src.pipeline import run_pipeline as _run_pipeline


class _PipelineAdapter:
    """Thin adapter so old `graph.ainvoke(state)` call sites still work."""
    async def ainvoke(self, state):
        return await _run_pipeline(state)


def compile_graph() -> _PipelineAdapter:
    return _PipelineAdapter()


def build_graph() -> _PipelineAdapter:
    return _PipelineAdapter()
