"""Drives Runner.plan / Runner.execute.

LangGraphOrchestrator is the production path: a StateGraph that routes each planned step to an
AI or action node and loops until the run finishes or pauses. LocalOrchestrator is the same loop
without the dependency, for offline tests and the demo. The one used is stored on the execution.
Persistence lives in the database (no LangGraph checkpointer), so pause/resume survives restarts.
"""

import uuid
from typing import TypedDict

from app.engine.runner import Runner, Session

AI_PREFIX = "ai_"


class LocalOrchestrator:
    name = "local"

    def __init__(self, runner: Runner):
        self.runner = runner

    def run(self, execution_id: str) -> bool:
        session = self.runner.claim(execution_id, str(uuid.uuid4()), self.name)
        if session is None:
            return False
        self.drive(session)
        return True

    def drive(self, session: Session) -> None:
        while (node_id := self.runner.plan(session)) is not None:
            if not self.runner.execute(session, node_id):
                return


class _State(TypedDict):
    next_node: str | None
    keep_going: bool


class LangGraphOrchestrator(LocalOrchestrator):
    name = "langgraph"

    def __init__(self, runner: Runner):
        super().__init__(runner)
        try:
            from langgraph.graph import END, START, StateGraph
        except ImportError as exc:
            raise RuntimeError("ORCHESTRATOR=langgraph requires the 'langgraph' package") from exc
        self._graph_types = (StateGraph, START, END)

    def build_graph(self, session: Session):
        StateGraph, START, END = self._graph_types

        def plan(state: _State) -> dict:
            return {"next_node": self.runner.plan(session)}

        def execute(state: _State) -> dict:
            return {"keep_going": self.runner.execute(session, state["next_node"])}

        def route_plan(state: _State) -> str:
            if state["next_node"] is None:
                return END
            node_type = session.definition.node(state["next_node"]).type
            return "ai_step" if node_type.startswith(AI_PREFIX) else "action_step"

        def route_step(state: _State) -> str:
            return "plan" if state["keep_going"] else END

        graph = StateGraph(_State)
        graph.add_node("plan", plan)
        graph.add_node("ai_step", execute)
        graph.add_node("action_step", execute)
        graph.add_edge(START, "plan")
        graph.add_conditional_edges("plan", route_plan, ["ai_step", "action_step", END])
        graph.add_conditional_edges("ai_step", route_step, ["plan", END])
        graph.add_conditional_edges("action_step", route_step, ["plan", END])
        return graph.compile()

    def drive(self, session: Session) -> None:
        steps = sum(n.retry.max_attempts for n in session.definition.nodes)
        self.build_graph(session).invoke(
            {"next_node": None, "keep_going": True}, config={"recursion_limit": 2 * steps + 10}
        )
