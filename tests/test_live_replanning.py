"""Prove online information release, safe mid-edge behaviour and real reroute receipts."""

import copy

import pytest
from fastapi.testclient import TestClient

from algorithms.v2_types import Algorithm, Case, Solution
from api.main import app
from benchmarks.v2.corpus import load_case
from core.live_report import export_session, snapshot
from core.live_session import LiveSession, initial_plan


def test_future_closures_are_hidden_and_replanning_occurs_at_the_next_junction() -> None:
    observed: list[Case] = []

    def spy(case: Case, algorithm: Algorithm, seed: int, iterations: int) -> Solution:
        observed.append(copy.deepcopy(case))
        return initial_plan(case, algorithm, seed, iterations)

    case = load_case("edge_closure_detour")
    session = LiveSession(case, "greedy", 42, plan=spy)
    assert observed[0]["events"] == []
    assert session.planner.case["events"] == []
    initial_snapshot = snapshot(session)
    assert any("X_D" in s["edge_ids"] for r in session.initial_solution["routes"]
               for s in r["stops"])
    session.advance(1)
    assert initial_snapshot["revealed_events"] == []
    assert session.planner.notifications[0][0]["at_minute"] == 1
    fleet = session.planner.notifications[0][1]
    assert fleet[0].in_transit is not None
    assert fleet[0].in_transit["edge_id"] == "A_X"
    assert not snapshot(session)["reroutes"]
    session.advance(2)
    reroute = snapshot(session)["reroutes"][0]
    assert reroute["at_minute"] == 2 and reroute["node_id"] == "X"
    assert reroute["old_edge_ids"] == ["X_D"]
    assert reroute["new_edge_ids"] == ["X_C", "C_D"]
    assert session.vans[0].leg_edges == ["A_X"]
    session.advance(8)
    exported = export_session(session)
    assert exported["evaluation"]["complete"]
    assert exported["evaluation"]["distance_km"] == pytest.approx(4.9)
    assert exported["evaluation"]["makespan_minutes"] == 8
    assert set(exported["solution"]) == {"routes"}
    assert set(exported["reroute_log"]) == {"reroutes"}


def test_unannounced_user_closure_changes_only_remaining_paths() -> None:
    case = load_case("edge_closure_detour")
    case["events"] = []
    session = LiveSession(case, "greedy", 42)
    session.advance(1)
    active = copy.deepcopy(session.vans[0].active)
    session.close_roads(["X_D", "D_X"])
    assert session.vans[0].active == active
    assert session.planner.notifications[0][0]["at_minute"] > 1
    session.advance(8)
    result = export_session(session)
    assert result["evaluation"]["complete"]
    assert result["reroute_log"]["reroutes"][0]["old_edge_ids"] == ["X_D"]
    assert result["evaluation"]["routes"][0]["edge_ids"] == ["A_X", "X_C", "C_D"]


@pytest.mark.parametrize("at,edge", [(0.5, "A_X"), (2.0, "X_D")])
def test_closing_an_entered_road_does_not_teleport_or_retroactively_invalidate_it(
    at: float, edge: str,
) -> None:
    case = load_case("edge_closure_detour")
    case["events"] = []
    session = LiveSession(case, "greedy", 42)
    session.advance(at)
    assert session.vans[0].active is not None
    assert session.vans[0].active["edge_id"] == edge
    session.close_roads([edge])
    session.advance(8)
    exported = export_session(session)
    assert exported["evaluation"]["complete"]
    assert exported["evaluation"]["makespan_minutes"] == 4
    assert exported["reroute_log"]["reroutes"] == []


def test_unreachable_and_late_routes_are_reported_incomplete_with_load_conserved() -> None:
    for late in (True, False):
        case = load_case("edge_closure_detour")
        if late:
            case["deadline_minutes"] = 5
        else:
            case["events"][0]["edge_ids"].append("X_C")
        session = LiveSession(case, "greedy", 42)
        session.advance(20)
        state = snapshot(session)
        assert state["terminal"] and not state["complete"]
        assert state["states"]["v0"]["blocked"]
        assert state["states"]["v0"]["load"] == 6
        total = sum(state["stocks"].values()) + sum(v["load"] for v in state["states"].values())
        assert total == 150
        with pytest.raises(ValueError, match="only after live completion"):
            export_session(session)


def test_chunking_is_deterministic_and_does_not_rewrite_completed_traversals() -> None:
    case = load_case("edge_closure_detour")
    first, second = LiveSession(case, "greedy", 42), LiveSession(case, "greedy", 42)
    for t in (0.25, 0.5, 1, 1.5, 2, 3, 5, 8):
        first.advance(t)
    second.advance(8)
    assert first.solution() == second.solution()
    assert snapshot(first)["reroutes"] == snapshot(second)["reroutes"]
    assert first.vans[0].traversals == second.vans[0].traversals


def test_live_api_revisions_hidden_schedule_exports_and_cleanup() -> None:
    client = TestClient(app)
    response = client.post("/api/v2/live", json={"case_id": "edge_closure_detour"})
    assert response.status_code == 200
    created = response.json()
    assert created["case"]["events"] == []
    assert created["snapshot"]["revealed_events"] == []
    path = f"/api/v2/live/{created['session_id']}"
    try:
        assert client.get(path + "/export").status_code == 409
        advanced = client.post(path + "/advance", json={"revision": 0, "until_minute": 1})
        assert advanced.status_code == 200
        assert advanced.json()["revealed_events"][0]["at_minute"] == 1
        stale = client.post(path + "/advance", json={"revision": 0, "until_minute": 2})
        assert stale.status_code == 409
        backwards = client.post(path + "/advance", json={"revision": 1, "until_minute": 0})
        assert backwards.status_code == 422
        unknown = client.post(path + "/closures", json={"revision": 1, "edge_ids": ["missing"]})
        assert unknown.status_code == 422
        completed = client.post(path + "/advance", json={"revision": 1, "until_minute": 8})
        assert completed.json()["complete"]
        exported = client.get(path + "/export").json()
        assert exported["evaluation"]["complete"]
        assert len(exported["reroute_log"]["reroutes"]) == 1
    finally:
        assert client.delete(path).json()["deleted"]
    assert client.get(path).status_code == 404
