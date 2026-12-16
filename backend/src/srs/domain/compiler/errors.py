"""Typed errors of the look compiler (RULES R3.6, P05 D5 / D6 / D7 / D11).

A frame is never half compiled: every error below stops `compile_frame`, and the ones that name a
look carry its **demand id** (the id Tier 2 placed it under, not the wire `look_id`).
"""

from __future__ import annotations

from srs.domain.errors import DomainError
from srs.domain.orbit.look_check import LookRefusal


class CompilerConfigInvalid(DomainError):  # noqa: N818 -- the name states the condition
    """A compiler configuration value breaks a stated rule; raised at start-up, never per frame."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field


class CompileInputInvalid(DomainError):  # noqa: N818 -- the name states the condition
    """The pack, a `LookSpec` or an id breaks a compiler input rule (D5, D6); `demand_id` names it.

    `demand_id` is None when the fault is not tied to one look (a frame id that does not match).
    """

    def __init__(self, demand_id: int | None, field: str, message: str) -> None:
        subject = "frame" if demand_id is None else f"demand {demand_id}"
        super().__init__(f"{subject}: {field}: {message}")
        self.demand_id = demand_id
        self.field = field


class LookRefused(DomainError):  # noqa: N818 -- the name states the condition
    """The last guard (P04 D2) refused a look: outside the fence at mid-dwell, or its class."""

    def __init__(self, demand_id: int, refusal: LookRefusal) -> None:
        super().__init__(f"demand {demand_id}: refused, {refusal.value}")
        self.demand_id = demand_id
        self.refusal = refusal


class LookOrderOverflow(DomainError):  # noqa: N818 -- the name states the condition
    """A look's order in its frame does not fit the 8 order bits of the wire look_id (DEC-029)."""

    def __init__(self, order: int, limit: int) -> None:
        super().__init__(f"order {order} is not below {limit}: the wire look_id would collide")
        self.order = order
        self.limit = limit


class RxOffsetOutOfRange(DomainError):  # noqa: N818 -- the name states the condition
    """A receive-beam offset does not fit an i16 in millidegrees (DEC-029 rule 2)."""

    def __init__(self, field: str, value_mdeg: int) -> None:
        super().__init__(f"{field}: {value_mdeg} mdeg does not fit a signed 16-bit field")
        self.field = field
        self.value_mdeg = value_mdeg
