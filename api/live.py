"""Bounded in-memory online sessions. Every mutation checks a revision and holds a lock."""

from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from threading import RLock
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from algorithms.v2_types import Algorithm
from benchmarks.v2.corpus import load_case
from core.live_report import export_session, snapshot
from core.live_session import LiveSession

router = APIRouter(prefix="/api/v2/live", tags=["Online demonstration (separate from benchmarks)"])


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    algorithm: Algorithm = "greedy"
    seed: int = Field(default=42, ge=0, le=2147483647)
    iterations: int = Field(default=80, ge=0, le=200)


class Advance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    until_minute: float = Field(ge=0, le=540, allow_inf_nan=False)


class Close(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    edge_ids: list[str] = Field(min_length=1, max_length=100)


@dataclass
class Record:
    session: LiveSession
    touched: float = field(default_factory=time.monotonic)
    lock: RLock = field(default_factory=RLock)


sessions: dict[str, Record] = {}
registry_lock = RLock()


def get_record(identifier: str) -> Record:
    with registry_lock:
        record = sessions.get(identifier)
        if record is None or time.monotonic() - record.touched > 1800:
            sessions.pop(identifier, None)
            raise HTTPException(404, "Live session expired; start a new one")
        record.touched = time.monotonic()
        return record


@router.post("")
def start(request: Start) -> dict[str, Any]:
    try:
        case = load_case(request.case_id)
        session = LiveSession(case, request.algorithm, request.seed, request.iterations)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    identifier = uuid4().hex
    with registry_lock:
        for key in list(sessions):
            if time.monotonic() - sessions[key].touched > 1800:
                del sessions[key]
        if len(sessions) >= 8:
            raise HTTPException(429, "Eight live sessions are active; stop one to start another")
        sessions[identifier] = Record(session)
    public = copy.deepcopy(case)
    public["events"] = []
    return {"session_id": identifier, "case": public, "plan": session.initial_solution,
            "snapshot": snapshot(session)}


@router.post("/{identifier}/advance")
def advance(identifier: str, request: Advance) -> dict[str, Any]:
    record = get_record(identifier)
    with record.lock:
        if record.session.revision != request.revision:
            raise HTTPException(409, "Stale live revision; refresh the session state")
        try:
            record.session.advance(request.until_minute)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return snapshot(record.session)


@router.post("/{identifier}/closures")
def close(identifier: str, request: Close) -> dict[str, Any]:
    record = get_record(identifier)
    with record.lock:
        if record.session.revision != request.revision:
            raise HTTPException(409, "Stale live revision; refresh the session state")
        try:
            record.session.close_roads(request.edge_ids)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return snapshot(record.session)


@router.get("/{identifier}")
def status(identifier: str) -> dict[str, Any]:
    record = get_record(identifier)
    with record.lock:
        return snapshot(record.session)


@router.get("/{identifier}/export")
def export(identifier: str) -> dict[str, Any]:
    record = get_record(identifier)
    with record.lock:
        try:
            return export_session(record.session)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc


@router.delete("/{identifier}")
def stop(identifier: str) -> dict[str, bool]:
    with registry_lock:
        return {"deleted": sessions.pop(identifier, None) is not None}
