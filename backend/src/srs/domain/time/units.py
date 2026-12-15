"""Named time constants shared by the time rules (RULES R3.5)."""

from __future__ import annotations

# Calendar definition: one minute is 60 s, one second is 10^6 us.
US_PER_SECOND = 1_000_000
SECONDS_PER_MINUTE = 60
US_PER_MINUTE = SECONDS_PER_MINUTE * US_PER_SECOND

# One civil day is 86 400 s (24 h of 3600 s); leap seconds are not counted here.
SECONDS_PER_DAY = 86_400
US_PER_DAY = SECONDS_PER_DAY * US_PER_SECOND

# A frame must divide the minute so that a whole UTC minute is always a frame boundary and
# NEXT_MINUTE lands on the grid (P01 T2, ARCHITECTURE section 3).
FRAME_GRID_PERIOD_US = US_PER_MINUTE

# The send lead is at least one frame: a plan can never be sent after its frame starts
# (ARCHITECTURE section 3: tick k plans frame k + lead_frames; 2 default, 3 and 4 fallbacks).
MIN_LEAD_FRAMES = 1

# One millisecond is 10^3 us: the lattice AOS and LOS are reported on (GT PHY-10, to 1 ms).
US_PER_MS = 1_000
