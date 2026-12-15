"""The experiment kernel: its state machine and the pause / resume / stop arithmetic.

Pure functions on int64 microseconds UTC; no I/O and no clock reads (RULES R3.7, R4). T0 is
never changed here (RULES A9).
"""
