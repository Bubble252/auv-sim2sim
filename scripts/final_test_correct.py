#!/usr/bin/env python3
"""Final Test: Correct 12+5+3 observation with group-wise normalization."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from auv_sim2sim.stonefish_env import StonefishEnv
from auv_sim2sim.observation_correct import ObservationBuilderCorrect
from auv_sim2sim.policy_correct import BCPPOPolicyCorrect

# Config
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"

print("=" * 80)
print("Final Test: Correct 12+5+3 Observation + Group Normalization")
print("=" * 80)

# Load policy with correct observation format
print("\n[1/3] Loading policy...")
policy = BCPPOPolicyCorrect(CHECKPOINT, device='cpu')

if policy.normalizer is not None:
    print("✓ Group-wise normalization loaded:")
    print(f"  State mean[0:3]: {policy.normalizer.state_mean[:3].numpy()}")
    print(f"  Path mean[0:3]: {policy.normalizer.path_mean[:3].numpy()}")
    print(f"  Command mean: {policy.normalizer.command_mean.numpy()}")
else:
    print("⚠️ No normalization found")

obs_builder = ObservationBuilderCorrect(device='cpu', scenario='S1')
print("✓ Observation builder (12+5+3) with complete path projection")

# Run 100 steps
print("\n[2/3] Running 100 steps...")
with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario='S1') as env:
    state = env.reset()
    
    positions_x = [state.position[0]]
    
    for step in range(100):
        # Build observation with correct format
        state_12d, path_5d, command_3d = obs_builder.build_observation(
            position=state.position,
            attitude=state.attitude,
            angular_rate=state.angular_rate,
            velocity=state.velocity,
            heading_d=0.0,
            pitch_d=0.0,
            speed_d=1.5,
        )
        
        # Policy inference
        action = policy.infer_final(state_12d, path_5d, command_3d)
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
    print(f"[3/3] Results:")
    print(f"  Distance: {distance:.3f}m")
    print(f"  Duration: {duration_s:.2f}s")
    print(f"  Avg speed: {speed:.3f} m/s")
    print(f"  Expected: ~3.0m at 1.5 m/s")
    print("=" * 80)
    
    if speed > 1.0:
        print("✅ OBSERVATION FIX SUCCESSFUL!")
        print("   Speed maintained above 1.0 m/s")
        sys.exit(0)
    elif speed > 0.5:
        print("⚠️ PARTIAL SUCCESS - speed reduced but not collapsed")
        print(f"   Speed {speed:.3f} m/s (target 1.5 m/s)")
        sys.exit(0)
    else:
        print("❌ FIX DID NOT WORK - speed still collapsed")
        sys.exit(1)
