# ICD v3: the scheduler to board wire contract

Frozen by [ADR 0005](../docs/adr/0005-icd-v3.md). This file is the reference a board or simulator developer codes against. The code is `backend/src/srs/domain/icd/` (pure bytes in, bytes out); the vectors are copied from the golden tests (`GT_ICD`, `GT_CORE`) and checked by `tests/golden/test_ICD-0*.py` and `test_CMP-0*.py`.

Status of each message:

| Type | Name | Direction | Status |
|---|---|---|---|
| 0x11 | FRAME_PLAN | scheduler to board | **FROZEN**, hex vector ICD-02 |
| 0x10 | GPS_HEARTBEAT | board to scheduler | **FROZEN**, hex vector ICD-01 |
| 0x08 | FRAME_ACK | board to scheduler | **PROVISIONAL**: frozen by the loop, awaiting the hardware team |
| 0x12 | LOOK_CANCEL | scheduler to board | **PROVISIONAL** |
| 0x13 | LOOK_EXECUTED | board to scheduler | **PROVISIONAL** |
| 0x0A | DETECTION | board to scheduler | **PROVISIONAL** |
| 0x04 | OP_MODE | scheduler to board | **PROVISIONAL** |

A provisional body is a complete, tested layout (round trip and exact-length tests) with no independent hex vector, because no source gives one. Changing it costs an ADR amendment.

## 1. Conventions

- **Endianness:** big-endian, every multi-byte field.
- **Times:** whole microseconds UTC, `i64` (`t_frame_us`, `t_start_us`, `timestamp_us`, `gps_utc_us`, `t_exec_us`, `t_us`, `at_us`). Durations (`dwell_us`) are `u32` microseconds.
- **Angles:** whole millidegrees. Azimuth `0..359 999` (clockwise from true north); elevation `-90 000..90 000`. Offsets are `i16` millidegrees.
- **Ranges:** whole metres, `u32`.
- **Integers only** on the wire: no floats.
- **Out of range is an error, never a wrap:** an encoder or decoder that meets a value outside its wire type or enumeration raises `IcdFieldOutOfRange` naming the field. Encoders and decoders share one range check, so a value that cannot be encoded cannot be decoded either.

## 2. Datagram

| Offset | Size | Field | Type | Value |
|---|---|---|---|---|
| 0 | 2 | sync | u16 | `0xA55A` |
| 2 | 1 | version | u8 | `3` |
| 3 | 1 | type | u8 | message type (table above) |
| 4 | 4 | seq | u32 | sender sequence number (not in the plan digest) |
| 8 | 8 | timestamp_us | i64 | send time, UTC (not in the plan digest) |
| 16 | 2 | payload_len | u16 | bytes of the body |
| 18 | n | body | | the message body |
| 18 + n | 4 | crc32 | u32 | CRC32 (zlib / IEEE 802.3) over bytes `0 .. 17 + n` |

Header 18 B, trailer 4 B, **overhead 22 B**. CRC check value: `crc32("123456789") = 0xCBF43926`. MTU 1472 B (UDP over Ethernet 1500; ASSUMPTION, a call parameter of the fragmenter).

### Reject order

`decode_datagram` checks in this order and stops at the first failure. Every reject is a typed error under `IcdError`; no partial object is ever returned.

| # | Check | Error | Notes |
|---|---|---|---|
| 1 | sync is `0xA55A` | `BadSync` | a truncated input with a wrong prefix is reported here |
| 2 | version is 3 | `BadVersion` | |
| 3 | length: at least 22 B and `len = 22 + payload_len` | `LengthMismatch` | truncation, an extra byte and a wrong `payload_len` all land here |
| 4 | CRC32 matches | `CrcError` | a flipped type byte is a `CrcError`, not an `UnknownType` |
| 5 | type is one of the seven | `UnknownType` | only reachable with a valid CRC |
| 6 | the body parses exactly (counts agree with the length, enumerations and angles in range) | `LengthMismatch` / `IcdFieldOutOfRange` / `FragmentError` | body-level |

Vector ICD-04: every one of the 688 bits of the ICD-02 datagram flipped one at a time gives 16 `BadSync`, 8 `BadVersion`, 16 `LengthMismatch` and 648 `CrcError`, and never a decoded object. Vector ICD-05: type `0x7F` with a valid CRC gives `UnknownType`; `payload_len` off by one in either direction, a truncated or an extended datagram gives `LengthMismatch`.

## 3. FRAME_PLAN 0x11 (FROZEN)

Body header, 20 B:

| Field | Type | Meaning |
|---|---|---|
| experiment_id | u32 | |
| frame_id | u32 | the frame this plan is for |
| t_frame_us | i64 | start of that frame, UTC |
| n_looks | u8 | looks **in this datagram** (see fragmentation) |
| flags | u8 | **reserved, emitted 0** (bits reserved, Q-board); carried as any u8 on decode |
| frag_idx | u8 | index of this fragment, `0 .. frag_cnt - 1` |
| frag_cnt | u8 | number of fragments, at least 1 |

Then `n_looks` looks, each 40 B plus its rx entries:

| Field | Type | Meaning |
|---|---|---|
| look_id | u32 | wire id, `(frame_id mod 2^24) * 256 + order`; **0 is valid** |
| task_id | u32 | tag: low 32 bits of the task id; **0 = no task** (search); a non-zero id whose low 32 bits are 0 is sent as `0xFFFFFFFF` |
| class | u8 | class byte of the **original** class (default CONFIRM 0, TRACK 1, CUED 2, SEARCH 3) |
| waveform_id | u16 | row of the waveform table; the board owns the PRI (the plan carries no PRI) |
| n_rx | u8 | rx entries that follow, `1 .. 255` (0 is refused) |
| t_start_us | i64 | start of the dwell, UTC |
| dwell_us | u32 | `n_pulses x PRI` of the class; may run past the end of the frame (spill look) |
| tx_az_mdeg | i32 | transmit azimuth at **mid-dwell**, `0 .. 359 999`, absolute |
| tx_el_mdeg | i32 | transmit elevation at mid-dwell, `-90 000 .. 90 000`, absolute |
| gate_start_m | u32 | range gate start, metres |
| gate_end_m | u32 | range gate end, metres |

Then `n_rx` rx entries, 4 B each: `az_off_mdeg i16`, `el_off_mdeg i16`: the receive beam relative to the transmit direction (rule below). Look size is `40 + 4 * n_rx` bytes.

Rules:

- **Pointing** is absolute azimuth / elevation (azimuth clockwise from true north, elevation above the horizon), not boresight relative: ICD-02 carries azimuth 102.266 degrees, outside the +-60 degrees fence about north. The frame is configuration (`SRS_COMPILER_POINTING_FRAME`, only `ABSOLUTE_AZEL` is built; Q-board).
- **Mid-dwell pointing:** the direction is that of the target at `t_start_us + dwell_us // 2`, over the **whole** dwell (a spill look too). Rounding is to the nearest millidegree (error at most 0.0005 degrees against the 0.01 degree tolerance); an azimuth that rounds to 360 000 is sent as 0.
- **Light time:** the aberration is about 0.0015 degrees at 300 and at 2000 km, below the 0.01 degree tolerance: no correction is applied.
- **rx entries:** the first entry is the centre beam (0, 0); then up to six outer beams (a look with fewer than 7 entries carries the first `n_rx` of them) at true angle `squint = (sqrt(3) / 2) * beamwidth` from the look direction, at bearings 0, 60, ..., 300 degrees (bearing 0 = increasing azimuth, counter-clockwise in azimuth / elevation). They are laid out in the tangent plane of the look direction (direction cosines), never as raw azimuth / elevation offsets. `az_off_mdeg` is **delta azimuth**, wrapped to (-180, 180] degrees before rounding, **not** the cross-elevation angle delta-azimuth times cos(elevation); `el_off_mdeg` is delta elevation. An offset outside `i16` is a typed compile error (`RxOffsetOutOfRange`), never a silent wrap. The board's reading of `az_off_mdeg` and its cluster layout are Q-board.
- **Gate:** `gate_start_m = floor(R_mid - h)`, `gate_end_m = ceil(R_mid + h)` about the **mid-dwell** range `R_mid`, `h` = gate half-length (default 20 000 m). It is never widened by the range walk. For every look `gate_end_m` is at most the class window `r_max_m` and `gate_start_m` at least the class blind range `c (tau + t_rec) / 2`; a look that breaks either is not compiled (typed error naming the demand). Where a time gate is needed the rule is `floor(2 R_min / c)` to `ceil(2 R_max / c)` microseconds, never one rounded delay.
- **DEGRADED never reaches the board.** `BOX_TOO_WIDE`, `STALE_TLE` and `GATE_TOO_SHORT` are plan metadata kept off the wire and outside the digest; `flags` is 0.
- **No `max_rx_per_frame` or look-count limit in the codec:** the compiler enforces `max_rx_per_frame` (default 140, at most 256); the codec only checks the wire types. A plan holds at most 255 looks (u8 `n_looks`; see ADR 0005, open point FND-021).

### Plan digest

`sha256` over the encoded **unfragmented** body (`frag_idx` 0, `frag_cnt` 1): experiment, frame, `t_frame_us`, looks and rx entries. The header `seq` and `timestamp_us` and the fragment indices are not inputs, so a 30 ms resend and a re-fragmentation at another MTU give the same digest.

### Fragmentation

A datagram carries whole looks, never a split look, in time order, at most `floor((mtu - 22 - 20) / (40 + 4 * n_rx))` looks of a uniform `n_rx` (looks of different `n_rx` are packed by byte size). Each fragment repeats `experiment_id`, `frame_id`, `t_frame_us` and `flags`, with its own `frag_idx` of `frag_cnt`. The reassembler accepts any arrival order and rejects, with `FragmentError`, a gap, a duplicate, an index outside the count, fragments that disagree on the plan header or on `frag_cnt`, and an empty set. A look larger than a datagram, an MTU outside 42 .. 65 557 B, or more than 255 fragments is a `FragmentError` too. An empty plan is one fragment with no looks.

## 4. GPS_HEARTBEAT 0x10 (FROZEN)

Body, 13 B: `gps_utc_us i64`, `pps_locked u8` (any u8 is carried; 1 means locked), `offset_ns i32`.

## 5. Provisional bodies

| Type | Body | Fields |
|---|---|---|
| 0x08 FRAME_ACK | 12 B | `experiment_id u32, frame_id u32, frag_idx u8, status u8 (0 OK, 1 REJECT), reason u16` |
| 0x12 LOOK_CANCEL | 9 + 4n B | `experiment_id u32, frame_id u32, n u8, look_id u32 x n`; n = 0 cancels the whole frame |
| 0x13 LOOK_EXECUTED | 19 B | `look_id u32, frame_id u32, t_exec_us i64, status u8 (0 DONE, 1 SKIPPED, 2 REJECTED), reason u16` |
| 0x0A DETECTION | 31 B | `look_id u32, det_idx u8, t_us i64, az_mdeg i32, el_mdeg i32, range_m u32, doppler_hz i32, snr_cdb i16` |
| 0x04 OP_MODE | 13 B | `cmd u8 (1 START, 2 STOP, 3 PAUSE, 4 RESUME), experiment_id u32, at_us i64` |

Each decoder requires the exact length (`LengthMismatch` otherwise, never a partial object); a status or command outside its enumeration is `IcdFieldOutOfRange`; a DETECTION azimuth or elevation outside its range is `IcdFieldOutOfRange` (azimuth uses the same `0 .. 359 999` as a look, ASSUMPTION; GT_ICD says 0 to 360 000).

**Doppler sign (DETECTION `doppler_hz`):** a **closing** target is **positive**, and the value is **two-way** (`f_D = -2 * range_rate * f_carrier / c`, `range_rate` positive when the range grows). At 7 km/s and a 1 GHz carrier that is +-46.7 kHz, which fits `i32` for any plausible carrier (Q-band).

**Correlation:** inbound reports are matched by `look_id`, never by the wire `task_id`. LOOK_EXECUTED carries `frame_id` and matches (experiment, frame, look). DETECTION carries only `look_id` and matches the newest look row of the current experiment with that `look_id`, sent within the last 2^23 frames; no match is logged and dropped (DEC-030).

## 6. Vectors (exact)

**ICD-01** GPS_HEARTBEAT, seq 7, timestamp T0 = 1793873100000000 us, body `gps_utc_us = T0, pps_locked = 1, offset_ns = -250`; 35 bytes:

```
a55a03100000000700065f84a0e5cb00000d00065f84a0e5cb0001ffffff069f311bb2
```

**ICD-02** FRAME_PLAN, seq 8, timestamp T0 - 200000; experiment 42, frame 0, `t_frame_us` T0, 1 look, flags 0, fragment 0 of 1; look 1001, task 77, class 1, waveform 3, `n_rx` 1, `t_start_us` T0, dwell 20000, az 102266, el 82357, gate 845000 to 885000, rx (0, 0); 86 bytes:

```
a55a03110000000800065f84a0e2bdc000400000002a0000000000065f84a0e5cb0001000001000003e90000004d0100030100065f84a0e5cb0000004e2000018f7a000141b5000ce4c8000d810800000000971bc05b
```

ICD-02 is a **codec vector, not a compiler output**: el 82.357 degrees is outside the default fence, waveform 3 does not hold the 885 km gate end, and a dwell of 20 000 us is not a whole number of PRIs. The compiler's gate golden is CMP-03.

**ICD-03** 50 looks with 7 rx entries each at MTU 1472: at most 21 looks per datagram `((1472 - 22 - 20) / 68)`, `frag_cnt` 3 with 21 / 21 / 8 looks, datagrams of 1470 / 1470 / 586 B, every datagram at most 1472 B, reassembly in any order gives the original plan, a missing or duplicate fragment gives `FragmentError`. This plan is a codec vector, not a P04-legal frame (a frame holds at most 20 seven-rx looks under `max_rx_per_frame` 140).

**CMP-03** a predicted range 865 000 m with half-length 20 000 m gives the gate 845 000 to 885 000 m.

**CMP-02** the T2-01 `FramePack` (frame 1000, experiment 42, every look with the 7-beam cluster, the one-class test table of PRI 5000 us) compiles to a 360 B body (`20 + 5 * (40 + 7 * 4)`) with digest

```
c4c57ef6d74285084e047d1aab899b7045bd2a23c2d61974f3adde6440722de2
```

recorded when the compiler was first built (the golden says "records its own when first built; a change needs an ADR"). **Independent reproduction by a Reviewer is pending** at the time of this record.

## 7. Open hardware questions (configuration, never constants)

See ADR 0005, section "Open hardware questions": the pointing frame, delta-azimuth meaning and cluster layout, tau and t_rec per class, the class byte table, waveform ids, `max_rx_per_frame`, search-look rx entries, `max_spill_per_frame`, detection contents, GPS limits and the carrier.
