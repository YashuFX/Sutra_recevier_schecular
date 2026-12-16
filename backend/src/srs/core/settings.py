"""Runtime settings: `SRS_*` environment variables, secrets from `*_FILE` (RULES R6.7).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/settings.py (RULES R1.6), reduced to
the P00 needs and moved from PostgreSQL to MySQL 8.4 plus Redis 7 (DEC-010).

`SRS_DB_PASSWORD_FILE=/run/secrets/db_api_password` is read once at start-up; the value is held
as a `SecretStr`, so it never shows up in a repr, a log line or a traceback. The URL helpers build
plain strings (this module must not import SQLAlchemy: `api` reaches it, RULES A3) and the string
carries the password: pass it to a driver, never to a logger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from srs.domain.compiler.config import (
    DEFAULT_ICD_CLASS,
    CompilerConfig,
    pointing_frame_of,
)
from srs.domain.orbit.beam import BeamConfig
from srs.domain.orbit.cue import CueModel
from srs.domain.orbit.errors import WaveformTableInvalid
from srs.domain.orbit.search import SearchConfig
from srs.domain.orbit.site import DEFAULT_T_MIN_S, Fence, RadarSite, Site
from srs.domain.orbit.waveform import WaveformTable, largest_dwell_us, table_from_limits
from srs.domain.tier1.candidates import CandidatePolicy
from srs.domain.tier1.capacity import Budget, cap_from_decimal
from srs.domain.tier1.config import Priority, PriorityValues, Tier1Config, Weights
from srs.domain.tier2.config import Tier2Config, check_placeable
from srs.domain.tier2.model import LookClass
from srs.domain.time.units import SECONDS_PER_DAY, US_PER_SECOND

DEFAULT_MYSQL_PORT = 3306  # the in-network port of the db container, not the host mapping
DEFAULT_REDIS_PORT = 6379  # the in-network port of the redis container
DEFAULT_DB_CONNECT_TIMEOUT_S = 2  # ASSUMPTION: keeps /health/ready answering while the db is down
DEFAULT_SERVICE_NAME = "srs-api"
DB_CHARSET = "utf8mb4"  # ADR 0001: the schema and every connection are utf8mb4
# Secret-bearing settings that may come from a `<name>_file` instead of the environment value.
_SECRET_FILE_PREFIXES = ("db", "redis")

# The radar site and its fence box: the Sutra values (DEC-020, ARCHITECTURE section 8). Every one
# is overridable with SRS_SITE_* / SRS_FENCE_*; the domain holds no site literal. Q-site2 (open):
# the Sutra front end puts the RX aperture about 450 m from this backend radar point.
# Source: Sutra backend/propagation/config.yaml `radar:`.
DEFAULT_SITE_LAT_DEG = 26.235936  # Guwahati
DEFAULT_SITE_LON_DEG = 91.951668
DEFAULT_SITE_HEIGHT_M = 112.59
# Source: Sutra frontend/.../simulation/site.ts `FENCE` (boresight, scan limit) and
# backend/propagation/config.yaml `fov:` (az, el and range limits).
DEFAULT_FENCE_BORESIGHT_AZ_DEG = 0.0  # true north
DEFAULT_FENCE_BORESIGHT_EL_DEG = 35.3
DEFAULT_FENCE_AZ_MIN_DEG = -60.0  # relative to the boresight azimuth
DEFAULT_FENCE_AZ_MAX_DEG = 60.0
DEFAULT_FENCE_EL_MIN_DEG = 10.0
DEFAULT_FENCE_EL_MAX_DEG = 70.0
DEFAULT_FENCE_RANGE_MIN_KM = 0.0
DEFAULT_FENCE_RANGE_MAX_KM = 2000.0
DEFAULT_FENCE_SCAN_LIMIT_DEG = 70.0  # off the array boresight
# Cue box (P02 T4, PHY-23). ASSUMPTION: no golden fixes k or the error growth. k = 3 is the
# 3-sigma box of GT PHY-23; 1 km at epoch plus 1 km/day is an order-of-magnitude along-track figure
# for a linear model valid for about 500-900 km altitude (Physics sign-off P02 F-03: age-squared
# term and calibration later). The literature it was recalled from (Vallado and Cefola, AAS 12-202,
# 2012; Flohrer et al., AMOS 2008) is UNVERIFIED (from memory; not looked up).
DEFAULT_CUE_K = 3.0
DEFAULT_CUE_SIGMA_EPOCH_M = 1000.0
DEFAULT_CUE_SIGMA_GROWTH_M_PER_DAY = 1000.0
# P04 D3. The age-squared (drag) term is 0 until residuals calibrate it (P10): PHY-23 unchanged.
# The stale-TLE backstop is an ASSUMPTION (Physics: "e.g. 3 days for perigee < 500 km"); the
# DEGRADED rule itself is geometric (P-N6, `cue.evaluate_cue`).
DEFAULT_CUE_SIGMA_ACCEL_M_PER_DAY2 = 0.0
DEFAULT_CUE_STALE_AGE_S = 3 * SECONDS_PER_DAY
# Beamwidth (DEC-024, P04 D5): 1, 3 or 5 degrees, default 3; the TX beamwidth defaults to it.
DEFAULT_BEAMWIDTH_DEG = 3.0
# Tier 1 (P03). Weights: proposed architecture section 2 and GT T1-01 (w_m 0.15, w_r 0.10; NOT
# Sutra's mapping, FND-010). Budgets: GT_CORE Tier 1 header / ARCHITECTURE section 8 (user: do not
# judge whether 140 is enough). Priority values, default mission importance and the 600 s horizon:
# Sutra scheduler_config.py / mission.py. Lead 60 s: GT_CORE. max_pass_s 1200 and the candidate
# policy below are ASSUMPTIONs (phase file P03; DEC-023 for the 10 pulses).
DEFAULT_TIER1_W_P = 0.40
DEFAULT_TIER1_W_T = 0.35
DEFAULT_TIER1_W_M = 0.15
DEFAULT_TIER1_W_R = 0.10
DEFAULT_PRIORITY_LOW = 0.0
DEFAULT_PRIORITY_NORMAL = 0.5
DEFAULT_PRIORITY_HIGH = 1.0
DEFAULT_MISSION_IMPORTANCE = 0.5
DEFAULT_TIER1_HORIZON_S = 600
DEFAULT_TIER1_ADMIT_LEAD_S = 60
DEFAULT_TIER1_MAX_PASS_S = 1200
DEFAULT_RX_BEAMS_TOTAL = 140
DEFAULT_RX_BEAMS_PER_OBJECT = 7
DEFAULT_TX_OCCUPANCY_CAP = 0.70
DEFAULT_CANDIDATE_REVISIT_S = 1  # ASSUMPTION: the revisit of the T1-04 scenario
DEFAULT_CANDIDATE_N_PULSES = 10  # DEC-023 (10 pulses per dwell)
# Waveform table (P04 D1 / D6, DEC-023). ASSUMPTION (Q-board, open): 250 km range classes up to the
# 2000 km fence edge plus a top class at fence edge + gate half-length; tau and t_recovery 0 until
# the board gives them (then PRI = ceil(2 R_max / c), the DEC-023 figure); duty limit 0.10 is a
# placeholder. The gate half-length 20 km is the ICD-02 gate (845000-885000 m around 865 km).
DEFAULT_WAVEFORM_CLASS_LIMITS_KM = "250,500,750,1000,1250,1500,1750,2000,2020"
DEFAULT_WAVEFORM_GATE_HALF_LENGTH_KM = 20.0
DEFAULT_WAVEFORM_PULSE_WIDTH_US = 0
DEFAULT_WAVEFORM_RECOVERY_US = 0
DEFAULT_WAVEFORM_MAX_DUTY = 0.10
# Tier 2 (P04, DEC-026 / DEC-027). frame_us 100000: ARCHITECTURE section 8. search_min_share 0.20
# and age_promote 3 are ASSUMPTIONs (GT_CORE T2 header); switch_guard_us 100 is US5027126;
# max_rx_per_frame 140 is the open question B2/B3; max_spill_per_frame 1 is the B-series question
# (the board executes one boundary-crossing look per frame; 0 forbids it).
DEFAULT_FRAME_US = 100_000
DEFAULT_TIER2_SEARCH_MIN_SHARE = 0.20
DEFAULT_TIER2_SWITCH_GUARD_US = 100
DEFAULT_TIER2_AGE_PROMOTE = 3
DEFAULT_TIER2_MAX_RX_PER_FRAME = 140
DEFAULT_TIER2_MAX_SPILL_PER_FRAME = 1
# Compiler (P05, DEC-028 / DEC-029). The pointing frame and the class byte numbering are the open
# hardware question Q-board: ASSUMPTION absolute az / el, and CONFIRM 0 / TRACK 1 / CUED 2 /
# SEARCH 3 (ICD-02's class 1 is TRACK). `max_rx_per_frame` is read from the Tier 2 key.
DEFAULT_COMPILER_POINTING_FRAME = "ABSOLUTE_AZEL"
# Search looks (P05 D3, ARCHITECTURE section 8). ASSUMPTIONs: the candidate pulse count (DEC-023)
# and a minimum of one pulse; the pulse count actually used is capped by the frame (F - g).
DEFAULT_SEARCH_PULSES = 10
DEFAULT_SEARCH_MIN_PULSES = 1
M_PER_KM = 1000.0
NONE_TEXT = "none"  # SRS_FENCE_RANGE_MAX_KM=none means no upper range limit


class Settings(BaseSettings):
    """All configuration of the backend processes, validated once at start-up."""

    model_config = SettingsConfigDict(env_prefix="SRS_", extra="ignore", frozen=True)

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    service_name: str = DEFAULT_SERVICE_NAME
    git_sha: str = "unknown"  # baked into the image by the GIT_SHA build arg (PLT-G01, PLT-G07)
    alembic_ini: Path = Path("alembic.ini")  # relative to the working directory (/app in Docker)

    db_host: str = "localhost"
    db_port: int = DEFAULT_MYSQL_PORT
    db_name: str = "srs"
    db_user: str
    db_password: SecretStr
    db_password_file: Path | None = None
    db_connect_timeout_s: int = DEFAULT_DB_CONNECT_TIMEOUT_S

    site_lat_deg: float = DEFAULT_SITE_LAT_DEG
    site_lon_deg: float = DEFAULT_SITE_LON_DEG
    site_height_m: float = DEFAULT_SITE_HEIGHT_M
    fence_boresight_az_deg: float = DEFAULT_FENCE_BORESIGHT_AZ_DEG
    fence_boresight_el_deg: float = DEFAULT_FENCE_BORESIGHT_EL_DEG
    fence_az_min_deg: float = DEFAULT_FENCE_AZ_MIN_DEG
    fence_az_max_deg: float = DEFAULT_FENCE_AZ_MAX_DEG
    fence_el_min_deg: float = DEFAULT_FENCE_EL_MIN_DEG
    fence_el_max_deg: float = DEFAULT_FENCE_EL_MAX_DEG
    fence_range_min_km: float = DEFAULT_FENCE_RANGE_MIN_KM
    fence_range_max_km: float | None = DEFAULT_FENCE_RANGE_MAX_KM
    fence_scan_limit_deg: float = DEFAULT_FENCE_SCAN_LIMIT_DEG
    t_min_s: int = DEFAULT_T_MIN_S  # ASSUMPTION (as in Samay): shortest pass worth planning
    cue_k: float = DEFAULT_CUE_K
    cue_sigma_epoch_m: float = DEFAULT_CUE_SIGMA_EPOCH_M
    cue_sigma_growth_m_per_day: float = DEFAULT_CUE_SIGMA_GROWTH_M_PER_DAY
    cue_sigma_accel_m_per_day2: float = DEFAULT_CUE_SIGMA_ACCEL_M_PER_DAY2
    cue_stale_age_s: int = DEFAULT_CUE_STALE_AGE_S

    beamwidth_deg: float = DEFAULT_BEAMWIDTH_DEG
    tx_beamwidth_deg: float | None = None  # None: the same as beamwidth_deg (Physics P-N5)

    tier1_w_p: float = DEFAULT_TIER1_W_P
    tier1_w_t: float = DEFAULT_TIER1_W_T
    tier1_w_m: float = DEFAULT_TIER1_W_M
    tier1_w_r: float = DEFAULT_TIER1_W_R
    tier1_priority_low: float = DEFAULT_PRIORITY_LOW
    tier1_priority_normal: float = DEFAULT_PRIORITY_NORMAL
    tier1_priority_high: float = DEFAULT_PRIORITY_HIGH
    tier1_default_mission_importance: float = DEFAULT_MISSION_IMPORTANCE
    tier1_horizon_s: int = DEFAULT_TIER1_HORIZON_S
    tier1_admit_lead_s: int = DEFAULT_TIER1_ADMIT_LEAD_S
    tier1_max_pass_s: int = DEFAULT_TIER1_MAX_PASS_S
    tier1_rx_beams_total: int = DEFAULT_RX_BEAMS_TOTAL
    tier1_rx_beams_per_object: int = DEFAULT_RX_BEAMS_PER_OBJECT
    tier1_tx_occupancy_cap: float = DEFAULT_TX_OCCUPANCY_CAP
    tier1_candidate_priority: Priority = Priority.NORMAL
    tier1_candidate_revisit_s: int = DEFAULT_CANDIDATE_REVISIT_S
    tier1_candidate_n_pulses: int = DEFAULT_CANDIDATE_N_PULSES

    frame_us: int = DEFAULT_FRAME_US
    tier2_search_min_share: float = DEFAULT_TIER2_SEARCH_MIN_SHARE
    tier2_switch_guard_us: int = DEFAULT_TIER2_SWITCH_GUARD_US
    tier2_age_promote: int = DEFAULT_TIER2_AGE_PROMOTE
    tier2_max_rx_per_frame: int = DEFAULT_TIER2_MAX_RX_PER_FRAME
    tier2_max_spill_per_frame: int = DEFAULT_TIER2_MAX_SPILL_PER_FRAME

    waveform_class_limits_km: str = DEFAULT_WAVEFORM_CLASS_LIMITS_KM
    waveform_gate_half_length_km: float = DEFAULT_WAVEFORM_GATE_HALF_LENGTH_KM
    waveform_pulse_width_us: int = DEFAULT_WAVEFORM_PULSE_WIDTH_US
    waveform_recovery_us: int = DEFAULT_WAVEFORM_RECOVERY_US
    waveform_max_duty: float = DEFAULT_WAVEFORM_MAX_DUTY

    search_pulses: int = DEFAULT_SEARCH_PULSES
    search_min_pulses: int = DEFAULT_SEARCH_MIN_PULSES

    compiler_pointing_frame: str = DEFAULT_COMPILER_POINTING_FRAME
    compiler_class_confirm: int = DEFAULT_ICD_CLASS[LookClass.CONFIRM]
    compiler_class_track: int = DEFAULT_ICD_CLASS[LookClass.TRACK]
    compiler_class_cued: int = DEFAULT_ICD_CLASS[LookClass.CUED]
    compiler_class_search: int = DEFAULT_ICD_CLASS[LookClass.SEARCH]

    redis_host: str = "localhost"
    redis_port: int = DEFAULT_REDIS_PORT
    redis_db: int = 0
    redis_password: SecretStr | None = None
    redis_password_file: Path | None = None

    @field_validator("fence_range_max_km", mode="before")
    @classmethod
    def _none_text_is_no_limit(cls, value: Any) -> Any:
        """`none` means no upper range limit for this field only (P02-R1-F01): a model-wide
        none-string would also turn a password spelled `none` into `None`."""
        if isinstance(value, str) and value.strip().lower() == NONE_TEXT:
            return None
        return value

    @model_validator(mode="before")
    @classmethod
    def _password_from_file(cls, data: Any) -> Any:
        """Fill each `*_password` from its `*_password_file`; setting both is a configuration
        error (the same rule for the database login and for Redis)."""
        if not isinstance(data, dict):
            return data
        filled = dict(data)
        for prefix in _SECRET_FILE_PREFIXES:
            file_key, password_key = f"{prefix}_password_file", f"{prefix}_password"
            if not filled.get(file_key):
                continue
            if filled.get(password_key):
                name = f"SRS_{prefix.upper()}_PASSWORD"
                raise ValueError(f"set {name} or {name}_FILE, not both")
            filled[password_key] = Path(filled[file_key]).read_text(encoding="utf-8").rstrip("\r\n")
        return filled

    def radar_site(self) -> RadarSite:
        """The configured site, fence box and minimum pass length as a domain value."""
        return RadarSite(
            Site(self.site_lat_deg, self.site_lon_deg, self.site_height_m),
            Fence(
                boresight_az_deg=self.fence_boresight_az_deg,
                boresight_el_deg=self.fence_boresight_el_deg,
                az_min_deg=self.fence_az_min_deg,
                az_max_deg=self.fence_az_max_deg,
                el_min_deg=self.fence_el_min_deg,
                el_max_deg=self.fence_el_max_deg,
                range_min_km=self.fence_range_min_km,
                range_max_km=self.fence_range_max_km,
                scan_limit_deg=self.fence_scan_limit_deg,
            ),
            self.t_min_s,
        )

    def cue_model(self) -> CueModel:
        """The configured cue box growth model as a domain value."""
        return CueModel(
            self.cue_k,
            self.cue_sigma_epoch_m,
            self.cue_sigma_growth_m_per_day,
            self.cue_sigma_accel_m_per_day2,
            self.cue_stale_age_s * US_PER_SECOND,
        )

    def beam_config(self) -> BeamConfig:
        """The configured beamwidths as a validated domain value (DEC-024: {1, 3, 5} degrees)."""
        tx_deg = self.beamwidth_deg if self.tx_beamwidth_deg is None else self.tx_beamwidth_deg
        return BeamConfig(self.beamwidth_deg, tx_deg)

    def tier1_config(self) -> Tier1Config:
        """The configured Tier 1 weights, budgets and timing as a validated domain value.

        The cap is built from its decimal text, never from the float itself (N1): 0.70 is 7/10,
        not 0.6999999999999999556.
        """
        return Tier1Config(
            weights=Weights(self.tier1_w_p, self.tier1_w_t, self.tier1_w_m, self.tier1_w_r),
            priority_values=PriorityValues(
                self.tier1_priority_low, self.tier1_priority_normal, self.tier1_priority_high
            ),
            default_mission_importance=self.tier1_default_mission_importance,
            horizon_s=self.tier1_horizon_s,
            admit_lead_s=self.tier1_admit_lead_s,
            max_pass_s=self.tier1_max_pass_s,
            budget=Budget(
                rx_beams_total=self.tier1_rx_beams_total,
                rx_beams_per_object=self.tier1_rx_beams_per_object,
                tx_occupancy_cap=cap_from_decimal(self.tier1_tx_occupancy_cap),
            ),
        )

    def waveform_table(self) -> WaveformTable:
        """The configured waveform classes (P04 D1), validated; one table for both tiers (D6).

        Start-up check (N-B2): the top class must hold the fence range limit plus the gate
        half-length, or a pass at the fence edge would have no waveform.
        """
        try:
            limits_km = [float(text) for text in self.waveform_class_limits_km.split(",")]
        except ValueError as error:
            raise WaveformTableInvalid(
                "class_limits_km", "must be comma-separated numbers"
            ) from error
        gate_m = self.waveform_gate_half_length_km * M_PER_KM
        table = table_from_limits(
            [km * M_PER_KM for km in limits_km],
            gate_m,
            self.waveform_pulse_width_us,
            self.waveform_recovery_us,
            self.waveform_max_duty,
        )
        fence_km = self.fence_range_max_km
        if fence_km is not None and table.r_max_m < fence_km * M_PER_KM + gate_m:
            raise WaveformTableInvalid(
                "class_limits_km", "the top class must hold the fence range limit plus the gate"
            )
        return table

    def tier2_config(self) -> Tier2Config:
        """The configured Tier 2 limits as a validated domain value (N-C1).

        Start-up check (DEC-026 rule 7): the largest waveform-class dwell, at the candidate pulse
        count (ASSUMPTION: confirm and tracker looks use no more pulses), plus the guard must be
        placeable, or the configuration is refused here and not frame by frame.
        """
        config = Tier2Config(
            frame_us=self.frame_us,
            search_min_share=self.tier2_search_min_share,
            switch_guard_us=self.tier2_switch_guard_us,
            age_promote=self.tier2_age_promote,
            max_rx_per_frame=self.tier2_max_rx_per_frame,
            max_spill_per_frame=self.tier2_max_spill_per_frame,
        )
        check_placeable(
            config, largest_dwell_us(self.tier1_candidate_n_pulses, self.waveform_table())
        )
        return config

    def search_config(self) -> SearchConfig:
        """The configured search-look sizing (P05 D3); invalid values are refused here."""
        return SearchConfig(
            frame_us=self.frame_us,
            switch_guard_us=self.tier2_switch_guard_us,
            search_pulses=self.search_pulses,
            search_min_pulses=self.search_min_pulses,
        )

    def compiler_config(self) -> CompilerConfig:
        """The configured compiler inputs as a validated domain value (P05 D6, D11).

        Start-up check (DEC-029 rule 4): `max_rx_per_frame` above 256 is refused here, because
        the wire look_id holds a look's order in 8 bits.
        """
        return CompilerConfig(
            radar_site=self.radar_site(),
            waveforms=self.waveform_table(),
            beam=self.beam_config(),
            cue_model=self.cue_model(),
            class_bytes={
                LookClass.CONFIRM: self.compiler_class_confirm,
                LookClass.TRACK: self.compiler_class_track,
                LookClass.CUED: self.compiler_class_cued,
                LookClass.SEARCH: self.compiler_class_search,
            },
            max_rx_per_frame=self.tier2_max_rx_per_frame,
            pointing_frame=pointing_frame_of(self.compiler_pointing_frame),
        )

    def candidate_policy(self) -> CandidatePolicy:
        """What a pass task takes from the operator: priority, revisit and pulses; the dwell is
        sized at R_max of each pass from the waveform table (DEC-023, N6, P04 D6)."""
        return CandidatePolicy(
            priority=self.tier1_candidate_priority,
            revisit_us=self.tier1_candidate_revisit_s * US_PER_SECOND,
            n_pulses=self.tier1_candidate_n_pulses,
            waveforms=self.waveform_table(),
        )

    def _mysql_url(self, scheme: str) -> str:
        user = quote(self.db_user, safe="")
        password = quote(self.db_password.get_secret_value(), safe="")
        return (
            f"{scheme}://{user}:{password}@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?charset={DB_CHARSET}"
        )

    @property
    def mysql_async_url(self) -> str:
        """The asyncmy URL of the API's pool. Contains the password: never log it."""
        return self._mysql_url("mysql+asyncmy")

    @property
    def mysql_sync_url(self) -> str:
        """The PyMySQL URL (Alembic, Celery workers). Contains the password: never log it."""
        return self._mysql_url("mysql+pymysql")

    @property
    def redis_url(self) -> str:
        """The Redis URL (Celery broker and backend, PING). Contains the password if set."""
        auth = ""
        if self.redis_password is not None:
            auth = f":{quote(self.redis_password.get_secret_value(), safe='')}@"
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"
