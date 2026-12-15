"""The default waveform table of the tests: the same classes as `Settings.waveform_table()`.

250 km steps to 2000 km plus a top class at 2020 km (fence edge + the ICD-02 gate half-length of
20 km), tau = t_recovery = 0, so PRI = ceil(2 R_max / c) (DEC-023). ASSUMPTION: Q-board.
"""

from __future__ import annotations

from srs.domain.orbit.waveform import WaveformTable, table_from_limits

GATE_HALF_LENGTH_M = 20_000.0  # ICD-02: gate 845000-885000 m around 865 km
DEFAULT_LIMITS_KM = (250, 500, 750, 1000, 1250, 1500, 1750, 2000, 2020)
DEFAULT_TABLE: WaveformTable = table_from_limits(
    [km * 1000.0 for km in DEFAULT_LIMITS_KM], GATE_HALF_LENGTH_M, 0, 0, 0.10
)
