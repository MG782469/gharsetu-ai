"""The five Round 1 agents are real units: every graph node belongs to one, and the trace and dashboard show them."""
import json
from pathlib import Path

from app.agents.graph import build_graph, run_turn  # noqa: F401
from app.agents.roster import AGENTS, NODE_AGENT, EVENT_AGENT, agent_activity
from app.ai.llm import FakeLLM
from app.service import CaseService
from app.storage.files import LocalFileStore
from app.storage.sqlite_repo import SqliteRepository
from tests.test_graph import NOW, SCRIPT, say

ROUND1 = {"document", "scheme", "cost", "finance", "recovery"}


def test_round1_five_agents_and_a_supervisor_exist():
    assert ROUND1 <= set(AGENTS) and "supervisor" in AGENTS
    for a in AGENTS.values():
        assert a["name"] and a["name_hi"] and a["does"]


def test_every_graph_node_belongs_to_an_agent(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "a.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    g = build_graph(svc, FakeLLM(SCRIPT), None, None)
    nodes = set(g.get_graph().nodes) - {"__start__", "__end__"}
    assert nodes <= set(NODE_AGENT), nodes - set(NODE_AGENT)
    assert set(NODE_AGENT.values()) <= set(AGENTS)


def test_trace_names_the_agent_that_handled_the_turn(tmp_path):
    svc = CaseService(SqliteRepository(str(tmp_path / "a.sqlite3")), LocalFileStore(str(tmp_path / "f")), lambda: NOW)
    g = build_graph(svc, FakeLLM(SCRIPT), None, None)
    say(g, button="consent:yes")
    out = say(g, image=b"AADHAAR")
    trace = " | ".join(out.events)
    assert AGENTS["document"]["name"] in trace
    assert AGENTS["recovery"]["name"] in trace  # the recovery agent checks blockers on every turn


def test_every_event_type_written_by_the_service_maps_to_an_agent():
    src = Path("app/service.py").read_text(encoding="utf-8")
    import re
    types = set(re.findall(r'_event\([^,]+,\s*"([A-Z_]+)"', src))
    assert types and types <= set(EVENT_AGENT), types - set(EVENT_AGENT)


def test_agent_activity_counts_events_per_agent():
    class E:
        def __init__(self, t):
            self.type, self.ts = t, NOW
    act = agent_activity([E("DOCUMENT_ADDED"), E("DOCUMENT_ADDED"), E("BLOCKER_RAISED"), E("SCREENED")])
    by = {a["key"]: a for a in act}
    assert by["document"]["count"] == 2 and by["recovery"]["count"] == 1 and by["scheme"]["count"] == 1
    assert by["cost"]["count"] == 0 and len(act) == len(AGENTS)
