# Current State - Goal1 Sim2Sim

**Last Updated**: 2026-12-02 05:01  
**Commit**: 818abb7  
**Branch**: main

---

## Active Work

**Goal**: Cross-simulator robustness evaluation (Sim2Sim)  
**Status**: 90% complete, observation refinement in progress  
**Blocker**: Path feature calculation mismatch causing 64% speed degradation

---

## Recent Changes (Session 2026-12-02)

1. Implemented 12+5+3 observation format (state, path, command)
2. Added group-wise normalization
3. Created `policy_correct.py` and `observation_correct.py`
4. Speed improved from 0.02 m/s → 0.54 m/s (target: 1.5 m/s)

---

## Next Actions

1. Fix path feature calculation by mirroring `auv-local/pc_path.py` (1.5h)
2. Verify history buffer requirements (0.5h)
3. Integration test targeting > 1.0 m/s (1h)

---

## Key Files Modified

- `src/auv_sim2sim/observation_correct.py` (new)
- `src/auv_sim2sim/policy_correct.py` (new)
- `scripts/final_test_correct.py` (new)
- `doc/UNDERSTANDING_CORRECTION.md` (new)

---

## Open Questions

1. Does 920-dim observation include history buffers? (~900 dims unaccounted)
2. Is path feature order: [cross_track, v_error, h_error, p_error, lookahead]?
3. Should we validate against PVS baseline first?
