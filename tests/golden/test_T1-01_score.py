"""T1-01: score. Golden source: GT_CORE.md (T1-01).

priority 0.8, deadline_urgency 0.5, mission 1.0, revisit 0.2 with the weights (0.40, 0.35, 0.15,
0.10) give S = 0.665 (tolerance 1e-12). The sum needs w_m 0.15 and w_r 0.10: with Sutra's key
mapping (revisit 0.15, "mode" 0.10) it would be 0.625 (FND-010), so a mutation test pins the
mapping.
"""

from __future__ import annotations

import pytest
from tests.golden.tier1_fixture import GT_WEIGHTS

from srs.domain.tier1.config import Weights
from srs.domain.tier1.score import ScoreFactors, weighted_score

pytestmark = pytest.mark.gate("T1-01")

FACTORS = ScoreFactors(
    priority=0.8, deadline_urgency=0.5, mission_importance=1.0, revisit_urgency=0.2
)
EXPECTED_SCORE = 0.665
TOLERANCE = 1e-12


def test_t1_01_score_is_0_665() -> None:
    assert weighted_score(FACTORS, GT_WEIGHTS) == pytest.approx(EXPECTED_SCORE, abs=TOLERANCE)


def test_t1_01_mutation_sutra_weight_mapping_gives_a_different_score() -> None:
    """Revisit 0.15 and mission 0.10 (Sutra's keys) would give 0.625 and must fail the golden."""
    swapped = Weights(w_p=0.40, w_t=0.35, w_m=0.10, w_r=0.15)
    assert weighted_score(FACTORS, swapped) != pytest.approx(EXPECTED_SCORE, abs=TOLERANCE)
    assert weighted_score(FACTORS, swapped) == pytest.approx(0.625, abs=TOLERANCE)


def test_t1_01_the_score_is_not_rounded() -> None:
    """Sutra rounds to 6 decimals; that manufactures ties. A 1e-9 difference must survive."""
    first = ScoreFactors(0.8, 0.5, 1.0, 0.2)
    second = ScoreFactors(0.8, 0.5, 1.0, 0.2 + 1e-8)
    assert weighted_score(second, GT_WEIGHTS) > weighted_score(first, GT_WEIGHTS)
