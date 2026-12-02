#!/usr/bin/env python3
"""Phase 3 Debug: Print detailed action information."""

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
print("Phase 3 Debug: Detailed Action Inspection")
print("=" * 80)

# Load policy
print("\n[1/2] Loading policy...")
policy = BCPPOPolicy(CHECKPOINT, device='cpu')
obs_builder = ObservationBuilder(device='cpu')
print("✓ Policy loaded")

# Run with detailed output
print("\n[2/2] Running 10 steps with detailed output...")
with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario='S1') as env:
    state = env.reset()
    
    print(f"\nInitial state:")
    print(f"  Position: {state.position}")
    print(f"  Velocity: {state.velocity}")
    
    for step in range(10):
        # Build observation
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
        
        # Policy inference (get BC, PPO, and final separately)
        bc_action, ppo_residual, final_action = policy.infer(state_20d, path_5d, command_3d)
        
        print(f"\nStep {step}:")
        print(f"  Position: x={state.position[0]:.3f}, y={state.position[1]:.3f}, z={state.position[2]:.3f}")
        print(f"  Velocity: u={state.velocity[0]:.3f}, v={state.velocity[1]:.3f}, w={state.velocity[2]:.3f}")
        print(f"  State[0:3]: {state_20d[:3].numpy()}")
        print(f"  Path[0:3]: {path_5d[:3].numpy()}")
        print(f"  BC action: [{bc_action[0].item():.4f}, {bc_action[1].item():.4f}, {bc_action[2].item():.4f}]")
        print(f"  PPO resid: [{ppo_residual[0].item():.4f}, {ppo_residual[1].item():.4f}, {ppo_residual[2].item():.4f}]")
        print(f"  Final act: [{final_action[0].item():.4f}, {final_action[1].item():.4f}, {final_action[2].item():.4f}]")
        
        # Step
        action_tuple = (final_action[0].item(), final_action[1].item(), final_action[2].item())
        state, done = env.step(action_tuple)
        
        if done:
            break
    
    final_x = state.position[0]
    distance = final_x - 0.0
    
    print(f"\n" + "=" * 80)
    print(f"After 10 steps:")
    print(f"  Final x: {final_x:.3f}m")
    print(f"  Distance: {distance:.3f}m")
    print(f"  Expected: ~0.30m (1.5 m/s * 0.2s)")
    print("=" * 80)
