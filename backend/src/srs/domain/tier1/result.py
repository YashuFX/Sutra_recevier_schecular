"""The result of one Tier 1 cycle and its canonical bytes (P03 T3, GT T1-06).

`Tier1Result` is a value: every task the cycle saw is in exactly one of its groups, so nothing is
dropped silently (Sutra's lesson in `unschedulable`). The canonical form is what T1-06 hashes:
JSON with sorted keys and no spaces, integers as integers, scores as `repr` floats (Python's
shortest round-trip form, the same text in every process) and exact occupancy as `"num/den"`
text. Changing this format changes the recorded T1-06 hash and needs an ADR.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from srs.domain.tier1.capacity import Usage
from srs.domain.tier1.task import Tier1Task, WaitReason


@dataclass(frozen=True, slots=True)
class Waiting:
    """A task that is not admitted this cycle, with the one reason why."""

    task: Tier1Task
    reason: WaitReason


@dataclass(frozen=True, slots=True)
class Tier1Result:
    """What one cycle decided.

    - `admitted`: newly admitted this cycle, in rank order;
    - `waiting`: candidates in the horizon that stay WAITING, in rank order, each with a reason;
    - `released`: admitted / active tasks whose end has passed (`end_us <= now`); budget freed;
    - `expired`: candidates whose end passed before they were admitted (lifecycle EXPIRED);
    - `beyond_horizon`: ids of candidates needed later than the horizon (not candidates yet);
    - `usage_after`: budget held by the still-held tasks plus the newly admitted ones.
    """

    now_us: int
    admitted: tuple[Tier1Task, ...]
    waiting: tuple[Waiting, ...]
    released: tuple[Tier1Task, ...]
    expired: tuple[Tier1Task, ...]
    beyond_horizon: tuple[int, ...]
    usage_after: Usage


def _task_json(task: Tier1Task) -> dict[str, Any]:
    return {
        "task_id": task.task_id,
        "score": task.score,
        "need_us": task.need_us,
        "end_us": task.end_us,
        "dwell_us": task.dwell_us,
        "revisit_us": task.revisit_us,
    }


def canonical_form(result: Tier1Result) -> dict[str, Any]:
    """The result as plain JSON values; the occupancy is exact text, never a float."""
    usage = result.usage_after
    return {
        "now_us": result.now_us,
        "admitted": [_task_json(task) for task in result.admitted],
        "waiting": [{"task": _task_json(w.task), "reason": w.reason.value} for w in result.waiting],
        "released": [_task_json(task) for task in result.released],
        "expired": [_task_json(task) for task in result.expired],
        "beyond_horizon": list(result.beyond_horizon),
        "usage_after": {
            "tasks": usage.tasks,
            "occupancy": f"{usage.occupancy.numerator}/{usage.occupancy.denominator}",
        },
    }


def canonical_json(result: Tier1Result) -> str:
    """Sorted keys, no spaces, ASCII: the same inputs give the same bytes (R3.9)."""
    return json.dumps(
        canonical_form(result), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )


def result_sha256(result: Tier1Result) -> str:
    return hashlib.sha256(canonical_json(result).encode("ascii")).hexdigest()
