"""Typed errors of the orbit area (RULES R3.6).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/errors.py (`OrbitError`)
(RULES R1.6), on P01's `DomainError` base.
"""

from __future__ import annotations

from srs.domain.errors import DomainError


class OrbitError(DomainError):
    """SGP4 refused a state (library error code 1..6) or the element set cannot be used.

    The code is the sgp4 library code and is never swallowed: the caller flags the satellite
    invalid and plans nothing for it (GT PHY-04, error codes 3 and 4 of the Vallado set).
    """

    def __init__(self, code: int, message: str, *, norad_id: int | None = None) -> None:
        super().__init__(f"SGP4 error {code}: {message}")
        self.code = code
        self.norad_id = norad_id
