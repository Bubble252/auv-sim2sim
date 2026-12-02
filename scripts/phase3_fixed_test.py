#!/usr/bin/env python3
"""Phase 3 Fixed Test: With empirical normalization."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from auv_sim2sim.stonefish_env import StonefishEnv
from auv_sim2sim.observation import ObservationBuilder
from auv_sim2sim.policy_inference import BCPPOPolicy

# Config
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"

print("=" * 80)
print("Phase 3 Fixed Test: With Empirical Normalization")
print("=" * 80)

# Load policy (with normalization)
print("\n[1/2] Loading policy with normalization...")
policy = BCPPOPolicy(CHECKPOINT, device='cpu')

if policy.norm_mean is not None:
    print(f"✓ Normalization loaded:")
    print(f"  Mean shape: {policy.norm_mean.shape}")
    print(f"  Std shape: {policy.norm_std.shape}")
    print(f"  Mean[0:3]: {policy.norm_mean[:3].numpy()}")
    print(f"  Std[0:3]: {policy.norm_std[:3].numpy()}")
else:
    print("⚠️ No normalization found in checkpoint")

# Build obs_builder with normalization
obs_builder = ObservationBuilder(
    device='cpu',
    norm_mean=policy.norm_mean,
    norm_std=policy.norm_std
)
print("✓ Observation builder configured with normalization")

# Run 100 steps
print("\n[2/2] Running 100 steps with normalization...")
with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario='S1') as env:
    state = env.reset()
    
    positions_x = [state.position[0]]
    
    for step in range(100):
        # Build observation (with normalization)
        state_20d, path_5d, command_3d = obs_builder.build_observation(
            position=state.position,
            attitude=state.attitude,
            angular_rate=state.angular_rate,
            velocity=state.velocity,
            target_heading=0.0,
            target_pitch=0.0,
            target_speed=1.5,
            path_length=env.path_length,
        )
        
        # Policy inference
        action = policy.infer_final(state_20d, path_5d, command_3d)
        action_tuple = (action[0].item(), action[1].item(), action[2].item())
        
        # Step
        state, done = env.step(action_tuple)
        positions_x.append(state.position[0])
        
        if step % 20 == 0:
            print(f"  Step {step}: x={state.position[0]:.3f}m, u={state.velocity[0]:.3f} m/s")
        
        if done:
            print(f"  Episode ended at step {step}")
            break
    
    final_x = state.position[0]
    distance = final_x - positions_x[0]
    duration_s = state.t
    speed = distance / duration_s if duration_s > 0 else 0.0
    
    print(f"\n" + "=" * 80)
    print(f"Results after 100 steps:")
    print(f"  Distance: {distance:.3f}m")
    print(f"  Duration: {duration_s:.2f}s")
    print(f"  Avg speed: {speed:.3f} m/s")
    print(f"  Expected: ~3.0m at 1.5 m/s")
    
    if speed > 1.0:
        print("✅ NORMALIZATION FIX SUCCESSFUL!")
        sys.exit(0)
    else:
        print("⚠️ Speed still low, may need further investigation")
        sys.exit(1)
