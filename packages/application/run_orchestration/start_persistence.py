"""Persist the RUNNING row only after compile/preflight/freeze succeed.

The canonical run row must not claim `RUNNING` while compile or preflight is still
running.  The service calls this helper after `freeze_manifest` and before executing
phases, so the row is visible to concurrent pause/cancel readers with both manifest
digests populated.  A concurrent cancellation wins: the CAS fails and execution is
not started.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, cast

from packages.application.run_orchestration.outcomes import RunOutcome
from packages.domain.run import ResearchRun
from packages.domain.run_state import ResearchRunState

_TERMINAL = ResearchRunState.terminal()


@dataclass(frozen=True, slots=True)
class StartPersistence:
    """Result of persisting the post-freeze RUNNING row."""

    run: ResearchRun
    outcome: RunOutcome | None = None


def release_unregistered_reservation(budget: Any, reservation_ref: str | None) -> None:
    """Release a preflight reservation that was never registered in `_reservation_refs`."""
    if budget is not None and reservation_ref:
        budget.release(reservation_ref)


def _load(store: Any, run_id: str) -> ResearchRun | None:
    if store is None:
        return None
    try:
        return cast(ResearchRun | None, store.get_run(run_id))
    except KeyError:
        return None


def _merge_fields(run: ResearchRun, existing: ResearchRun) -> ResearchRun:
    return replace(
        run,
        protocol_source=run.protocol_source or existing.protocol_source,
        protocol_body=run.protocol_body or existing.protocol_body,
        accept_authored_experiments=(
            run.accept_authored_experiments or existing.accept_authored_experiments
        ),
        trace_id=run.trace_id if run.trace_id is not None else existing.trace_id,
        program_id=run.program_id or existing.program_id,
        program_index=(
            run.program_index if run.program_index is not None else existing.program_index
        ),
        created_at=existing.created_at,
    )


def persist_running_start(
    deps: Any,
    run: ResearchRun,
    manifest: Any,
    command: Any,
) -> StartPersistence:
    """Persist `run` (already RUNNING with digests) using CAS when a prior row exists."""
    store = getattr(deps, "run_store", None)
    budget = getattr(deps, "budget", None)
    reservation_ref = getattr(manifest, "budget_reservation_ref", None)
    existing = _load(store, run.id.value)
    if existing is not None and existing.state in _TERMINAL:
        release_unregistered_reservation(budget, reservation_ref)
        return StartPersistence(
            run=existing,
            outcome=RunOutcome(
                run_id=run.id.value,
                state=existing.state,
                message=f"run is already {existing.state}; start abandoned",
            ),
        )
    merged = _merge_fields(run, existing) if existing is not None else run
    if store is None:
        return StartPersistence(run=merged)
    if existing is None:
        store.save_run(merged)
        return StartPersistence(run=merged)
    cas = getattr(store, "compare_and_set_run", None)
    token = getattr(command, "claim_token", None)
    if callable(cas):
        ok = cas(merged, existing.state, claim_token=token, clear_claim=True)
    else:
        store.save_run(merged)
        ok = True
    if ok:
        return StartPersistence(run=merged)
    current = _load(store, run.id.value) or merged
    release_unregistered_reservation(budget, reservation_ref)
    return StartPersistence(
        run=current,
        outcome=RunOutcome(
            run_id=run.id.value,
            state=current.state,
            message="run changed while start was being prepared; execution not started",
        ),
    )


__all__ = ["StartPersistence", "persist_running_start", "release_unregistered_reservation"]


def build_compilable_run(  # noqa: PLR0913 - 装配现场：编译前所需的六个输入
    *,
    deps: Any,
    protocol: Any,
    catalog: Any,
    project: Any,
    preflight_context: Any,
    command: Any,
) -> tuple[ResearchRun, Any, Any]:
    """Recover leases and compile/preflight before any RUNNING row is written."""
    from packages.application.run_orchestration.run_compile import compile_for_run

    deps.workflow.recover_expired_leases()
    run = ResearchRun(
        id=command.run_id,
        project_id=command.project_id,
        protocol_id=command.protocol_id,
        protocol_source=command.protocol_source,
        protocol_body=command.protocol_body,
    )
    run = run.transition(ResearchRunState.Transition.START_COMPILE)
    plan, report = compile_for_run(deps, protocol, catalog, project, preflight_context)
    if plan is not None and report.status.value != "FAIL":
        run = run.transition(ResearchRunState.Transition.COMPILE_OK)
        run = run.transition(ResearchRunState.Transition.PREFLIGHT_OK)
    return run, plan, report
