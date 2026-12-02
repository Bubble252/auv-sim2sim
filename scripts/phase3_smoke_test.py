#!/usr/bin/env python3
"""Phase 3 Smoke Test: Verify evaluation framework."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from auv_sim2sim.stonefish_env import StonefishEnv
from auv_sim2sim.observation import ObservationBuilder
from auv_sim2sim.policy_inference import BCPPOPolicy
from auv_sim2sim.evaluator import evaluate_episode, save_summary

# Config
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"
OUTPUT_DIR = Path("/tmp/goal1_smoke")

print("=" * 80)
print("Phase 3 Smoke Test")
print("=" * 80)

# Load policy
print("\n[1/3] Loading policy...")
policy = BCPPOPolicy(CHECKPOINT, device='cpu')
obs_builder = ObservationBuilder(device='cpu')
print("✓ Policy loaded")

# Run one evaluation
print("\n[2/3] Running S1 evaluation...")
with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario='S1') as env:
    result = evaluate_episode(
        env=env,
        policy=policy,
        obs_builder=obs_builder,
        config_name='alos_mod5_comp',
        seed=42001,
        save_trace=True,
        trace_path=OUTPUT_DIR / "trace.json",
    )
    
    save_summary(result, OUTPUT_DIR / "summary.json")
    
    print(f"✓ Episode completed")
    print(f"  Status: {result.status}")
    print(f"  Steps: {result.steps}")
    print(f"  Distance: {result.distance_traveled:.2f}m")
    print(f"  Speed: {result.avg_speed_mps:.2f} m/s")
    print(f"  Duration: {result.duration_s:.2f}s")
    print(f"  Success: {result.success}")

# Verify outputs
print("\n[3/3] Verifying outputs...")
summary_path = OUTPUT_DIR / "summary.json"
trace_path = OUTPUT_DIR / "trace.json"

if summary_path.exists():
    print(f"✓ Summary saved: {summary_path}")
else:
    print(f"❌ Summary missing: {summary_path}")
    sys.exit(1)

if trace_path.exists():
    print(f"✓ Trace saved: {trace_path}")
else:
    print(f"❌ Trace missing: {trace_path}")
    sys.exit(1)

print("\n" + "=" * 80)
if result.success:
    print("✅ SMOKE TEST PASSED")
    print("=" * 80)
    sys.exit(0)
else:
    print("⚠️ SMOKE TEST COMPLETED (episode did not reach success threshold)")
    print("=" * 80)
    sys.exit(0)
