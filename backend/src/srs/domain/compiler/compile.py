"""`compile_frame`: a `FramePack` becomes a `FramePlan` (P05 T1, D2, D5, D6, D10, D11).

New code on top of P02 (`radar.pointing_at`), P04 (`waveform`, `beam`, `look_check`, `cue`,
`tier2.model.FramePack`). Pure and deterministic (RULES R3.9): the same inputs give the same
bytes and sha256. Per look, in time order (the spill look last):

1. `t_start_us = t_frame_us + offset_us`; the dwell must equal `dwell_us(waveform_id, n_pulses)`
   of the table (one dwell source, DEC-023): the compiler never recomputes a PRI;
2. the last guard `refuse_look` (fence at mid-dwell, class window), a typed error naming the
   demand: a frame is never half compiled. A spill look (DEC-026: `t_start + dwell` past the end
   of its frame) is legal and compiles into its own frame's plan;
3. pointing at the **whole-dwell** mid-instant (PHY-25), `round(x * 1000)` mdeg;
4. the 7-beam rx cluster in true-angle space about that direction (D1, D7);
5. the range gate `[floor(R_mid - h), ceil(R_mid + h)]` about the mid-dwell range, never widened
   by the range walk (DEC-029 rule 3); `gate_start_m >=` blind range and `gate_end_m <=` the class
   `r_max_m` are typed errors (D14, D15), and the cue evaluation adds the DEGRADED
   `GATE_TOO_SHORT` when k sigma + |rho_dot| D / 2 > h;
6. wire ids (DEC-028): `look_id` from (frame, order), `task_id` tag, the original class byte.
"""

from __future__ import annotations

from collections.abc import Mapping

from srs.domain.compiler import cluster, geometry
from srs.domain.compiler.config import CompilerConfig
from srs.domain.compiler.errors import CompileInputInvalid, LookRefused
from srs.domain.compiler.identity import wire_look_id, wire_task_id
from srs.domain.compiler.plan import CompiledLook, FramePlan
from srs.domain.compiler.spec import LookSpec
from srs.domain.icd.frame_plan import frame_plan_digest
from srs.domain.icd.messages import FramePlanBody, PlanLook
from srs.domain.orbit import radar as radar_geometry
from srs.domain.orbit.beam import coverage_radius_deg
from srs.domain.orbit.cue import CueEvaluation, GateWindow, evaluate_cue
from srs.domain.orbit.errors import GateBeyondClass, GateInBlindRange
from srs.domain.orbit.look_check import refuse_look
from srs.domain.orbit.ports import propagator_sampler
from srs.domain.orbit.radar import Pointing
from srs.domain.orbit.waveform import check_gate
from srs.domain.orbit.waveform import dwell_us as table_dwell_us
from srs.domain.tier2.model import FramePack, PlacedLook


def _check_dwell(placed: PlacedLook, spec: LookSpec, cfg: CompilerConfig) -> None:
    expected_us = table_dwell_us(spec.waveform_id, spec.n_pulses, cfg.waveforms)
    if placed.dwell_us != expected_us:
        raise CompileInputInvalid(
            placed.look_id,
            "dwell_us",
            f"{placed.dwell_us} us is not n_pulses x PRI = {expected_us} us of waveform "
            f"{spec.waveform_id}",
        )


def _check_rx_count(placed: PlacedLook) -> None:
    if not 1 <= placed.n_rx <= cluster.MAX_CLUSTER_BEAMS:
        raise CompileInputInvalid(
            placed.look_id, "n_rx", f"must be 1..{cluster.MAX_CLUSTER_BEAMS}, got {placed.n_rx}"
        )


def _refuse_if_unbuildable(
    placed: PlacedLook, spec: LookSpec, t_start_us: int, cfg: CompilerConfig
) -> None:
    target = spec.target
    refusal = refuse_look(
        propagator_sampler(target.propagator, target.orbit, target.site),
        cfg.radar_site,
        t_start_us,
        placed.dwell_us,
        spec.waveform_id,
        cfg.waveforms,
    )
    if refusal is not None:
        raise LookRefused(placed.look_id, refusal)


def _gate_half_m(spec: LookSpec, cfg: CompilerConfig) -> float:
    """The gate half-length h: the table's (ICD-02 +-20 km) unless the spec narrows or widens it."""
    if spec.gate_half_length_m is not None:
        return spec.gate_half_length_m
    return cfg.waveforms.gate_half_length_m


def _checked_gate_m(
    placed: PlacedLook, spec: LookSpec, pointing: Pointing, cfg: CompilerConfig
) -> tuple[int, int]:
    """The ICD gate about the mid-dwell range; both class invariants hold or a typed error."""
    gate_start_m, gate_end_m = geometry.range_gate_m(pointing.range_m, _gate_half_m(spec, cfg))
    try:
        check_gate(spec.waveform_id, gate_start_m, gate_end_m, cfg.waveforms)
    except (GateInBlindRange, GateBeyondClass) as error:
        field = "gate_start_m" if isinstance(error, GateInBlindRange) else "gate_end_m"
        raise CompileInputInvalid(placed.look_id, field, str(error)) from error
    return gate_start_m, gate_end_m


def _cue_of(
    spec: LookSpec, pointing: Pointing, dwell_us: int, cfg: CompilerConfig
) -> CueEvaluation:
    return evaluate_cue(
        cfg.cue_model,
        spec.target.orbit.epoch_us,
        pointing.t_us,
        pointing.range_m,
        coverage_radius_deg(cfg.beam),
        GateWindow(_gate_half_m(spec, cfg), pointing.range_rate_mps, dwell_us),
    )


def _compile_look(
    order: int,
    placed: PlacedLook,
    spec: LookSpec,
    frame_id: int,
    t_frame_us: int,
    cfg: CompilerConfig,
) -> CompiledLook:
    t_start_us = t_frame_us + placed.offset_us
    _check_rx_count(placed)
    _check_dwell(placed, spec, cfg)
    _refuse_if_unbuildable(placed, spec, t_start_us, cfg)
    target = spec.target
    pointing = radar_geometry.pointing_at(
        target.propagator, target.orbit, target.site, t_start_us, placed.dwell_us
    )
    az_mdeg, el_mdeg = geometry.pointing_mdeg(pointing)
    gate_start_m, gate_end_m = _checked_gate_m(placed, spec, pointing, cfg)
    wire = PlanLook(
        look_id=wire_look_id(frame_id, order),
        task_id=wire_task_id(placed.task_id, placed.cls, placed.look_id),
        class_id=cfg.class_byte(placed.cls),
        waveform_id=spec.waveform_id,
        t_start_us=t_start_us,
        dwell_us=placed.dwell_us,
        tx_az_mdeg=az_mdeg,
        tx_el_mdeg=el_mdeg,
        gate_start_m=gate_start_m,
        gate_end_m=gate_end_m,
        rx=cluster.rx_cluster(pointing.azimuth_deg, pointing.elevation_deg, cfg.beam, placed.n_rx),
    )
    return CompiledLook(placed.look_id, wire, _cue_of(spec, pointing, placed.dwell_us, cfg))


def compile_frame(
    experiment_id: int,
    frame_id: int,
    t_frame_us: int,
    pack: FramePack,
    specs: Mapping[int, LookSpec],
    cfg: CompilerConfig,
) -> FramePlan:
    """The plan of frame `frame_id` (= `pack.frame_k`): one wire look per placed look, in order."""
    if frame_id != pack.frame_k:
        raise CompileInputInvalid(None, "frame_id", f"{frame_id} is not the pack's {pack.frame_k}")
    looks = []
    for order, placed in enumerate(pack.placed):
        spec = specs.get(placed.look_id)
        if spec is None:
            raise CompileInputInvalid(placed.look_id, "specs", "no LookSpec for this demand")
        looks.append(_compile_look(order, placed, spec, frame_id, t_frame_us, cfg))
    body = FramePlanBody(experiment_id, frame_id, t_frame_us, tuple(c.wire for c in looks))
    return FramePlan(body, frame_plan_digest(body), tuple(looks))
