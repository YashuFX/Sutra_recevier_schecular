"""T1-02: weights validation. Golden source: GT_CORE.md (T1-02).

Weights summing to 0.99, or with a negative weight, raise `ConfigInvalid`. The valid golden set
(0.40, 0.35, 0.15, 0.10) is accepted.
"""

from __future__ import annotations

import pytest

from srs.domain.tier1.config import Weights
from srs.domain.tier1.errors import ConfigInvalid

pytestmark = pytest.mark.gate("T1-02")


def test_t1_02_weights_summing_to_0_99_are_refused() -> None:
    with pytest.raises(ConfigInvalid):
        Weights(w_p=0.40, w_t=0.35, w_m=0.14, w_r=0.10)


def test_t1_02_a_negative_weight_is_refused_even_when_the_sum_is_one() -> None:
    with pytest.raises(ConfigInvalid):
        Weights(w_p=0.60, w_t=0.50, w_m=0.15, w_r=-0.25)


def test_t1_02_the_golden_weights_are_accepted() -> None:
    assert Weights(w_p=0.40, w_t=0.35, w_m=0.15, w_r=0.10).w_p == 0.40
