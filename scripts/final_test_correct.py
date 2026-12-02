#!/usr/bin/env python3
"""Final Test: Correct 12+5+3 observation with group-wise normalization."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from auv_sim2sim.stonefish_env import StonefishEnv
from auv_sim2sim.observation_correct import ObservationBuilderCorrect, DEFAULT_DESIRED_SPEED_MS
from auv_sim2sim.policy_correct import BCPPOPolicyCorrect

# Configuration constants
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"

# Test parameters (遵循代码规范，消除魔法数字)
SMOKE_TEST_STEPS = 100          # Smoke test 运行步数
PROGRESS_PRINT_INTERVAL = 20    # 进度打印间隔（步）
SPEED_THRESHOLD_SUCCESS = 1.0   # 速度成功阈值（m/s），来自 Goal Phase2 Gate
SPEED_THRESHOLD_PARTIAL = 0.5   # 速度部分成功阈值（m/s）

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

# Run smoke test
print(f"\n[2/3] Running {SMOKE_TEST_STEPS} steps...")
with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario='S1') as env:
    state = env.reset()

    positions_x = [state.position[0]]

    for step in range(SMOKE_TEST_STEPS):
        # Build observation with correct format
        state_12d, path_5d, command_3d = obs_builder.build_observation(
            position=state.position,
            attitude=state.attitude,
            angular_rate=state.angular_rate,
            velocity=state.velocity,
            heading_d=0.0,
            pitch_d=0.0,
            speed_d=DEFAULT_DESIRED_SPEED_MS,
        )

        # Policy inference
        action = policy.infer_final(state_12d, path_5d, command_3d)
        action_tuple = (action[0].item(), action[1].item(), action[2].item())

        # Step
        state, done = env.step(action_tuple)
        positions_x.append(state.position[0])

        if step % PROGRESS_PRINT_INTERVAL == 0:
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
    print(f"  Expected: ~{DEFAULT_DESIRED_SPEED_MS * 2.0:.1f}m at {DEFAULT_DESIRED_SPEED_MS} m/s")
    print("=" * 80)

    if speed > SPEED_THRESHOLD_SUCCESS:
        print("✅ OBSERVATION FIX SUCCESSFUL!")
        print(f"   Speed maintained above {SPEED_THRESHOLD_SUCCESS} m/s (Goal Phase2 Gate)")
        sys.exit(0)
    elif speed > SPEED_THRESHOLD_PARTIAL:
        print("⚠️ PARTIAL SUCCESS - speed reduced but not collapsed")
        print(f"   Speed {speed:.3f} m/s (target {DEFAULT_DESIRED_SPEED_MS} m/s)")
        sys.exit(0)
    else:
        print("❌ FIX DID NOT WORK - speed still collapsed")
        sys.exit(1)
