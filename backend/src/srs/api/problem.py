"""RFC 9457 problem+json bodies with a stable machine-readable `code` (RULES R3.6).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/api/problem.py (RULES R1.6), reduced to
the last-resort 500 the middleware sends; field errors and domain codes arrive with P07.
"""

from __future__ import annotations

import json
from http import HTTPStatus

PROBLEM_CONTENT_TYPE = "application/problem+json"
INTERNAL_ERROR_CODE = "INTERNAL"


def problem_body(
    *, status: HTTPStatus, code: str, corr_id: str, detail: str | None = None
) -> bytes:
    """A problem document. It never carries exception internals or a stack trace."""
    document: dict[str, object] = {
        "type": "about:blank",
        "title": status.phrase,
        "status": status.value,
        "code": code,
        "corr_id": corr_id,
    }
    if detail:
        document["detail"] = detail
    return json.dumps(document, sort_keys=True).encode("utf-8")
