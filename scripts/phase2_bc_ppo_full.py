#!/usr/bin/env python3
"""Phase 2: 完整的BC + PPO残差策略测试"""

import subprocess
import sys
import os
from pathlib import Path
import torch
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

try:
    from simple_path import build_path_features_s1
except:
    import importlib.util
    spec = importlib.util.spec_from_file_location("simple_path", Path(__file__).parent / "simple_path.py")
    simple_path = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(simple_path)
    build_path_features_s1 = simple_path.build_path_features_s1

# Config
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"

print("=" * 80)
print("Phase 2: BC + PPO残差策略完整测试")
print("=" * 80)

# Load checkpoint
print("\n[1/5] 加载checkpoint...")
checkpoint = torch.load(CHECKPOINT, map_location='cpu')
model_state = checkpoint['model_state_dict']

# Build BC networks
print("\n[2/5] 重建BC基策略...")
bc_actor = torch.nn.Sequential(
    torch.nn.Linear(131, 512),
    torch.nn.ELU(),
    torch.nn.Linear(512, 256),
    torch.nn.ELU(),
    torch.nn.Linear(256, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 3),
)
bc_state = {k.replace('frozen_bc_actor.', ''): v for k, v in model_state.items() if k.startswith('frozen_bc_actor.')}
bc_actor.load_state_dict(bc_state)
bc_actor.eval()
print("✓ BC Actor: 131→512→256→128→3")

bc_encoder = torch.nn.Sequential(
    torch.nn.Linear(20, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 60),
)
bc_encoder_state = {k.replace('frozen_bc_actor_encoder.network.', ''): v for k, v in model_state.items() if k.startswith('frozen_bc_actor_encoder.network.')}
bc_encoder.load_state_dict(bc_encoder_state)
bc_encoder.eval()
print("✓ BC Encoder: 20→128→128→60")

bc_path_encoder = torch.nn.Sequential(
    torch.nn.Linear(5, 64),
    torch.nn.ELU(),
    torch.nn.Linear(64, 64),
)
bc_path_state = {k.replace('frozen_bc_path_encoder.', ''): v for k, v in model_state.items() if k.startswith('frozen_bc_path_encoder.')}
bc_path_encoder.load_state_dict(bc_path_state)
bc_path_encoder.eval()
print("✓ BC Path encoder: 5→64→64")

# Build PPO networks
print("\n[3/5] 重建PPO残差策略...")
ppo_actor = torch.nn.Sequential(
    torch.nn.Linear(131, 512),
    torch.nn.ELU(),
    torch.nn.Linear(512, 256),
    torch.nn.ELU(),
    torch.nn.Linear(256, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 3),
)
ppo_state = {k.replace('actor.', ''): v for k, v in model_state.items() if k.startswith('actor.')}
ppo_actor.load_state_dict(ppo_state)
ppo_actor.eval()
print("✓ PPO Actor: 131→512→256→128→3")

ppo_encoder = torch.nn.Sequential(
    torch.nn.Linear(20, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 60),
)
ppo_encoder_state = {k.replace('actor_encoder.network.', ''): v for k, v in model_state.items() if k.startswith('actor_encoder.network.')}
ppo_encoder.load_state_dict(ppo_encoder_state)
ppo_encoder.eval()
print("✓ PPO Encoder: 20→128→128→60")

ppo_path_encoder = torch.nn.Sequential(
    torch.nn.Linear(5, 64),
    torch.nn.ELU(),
    torch.nn.Linear(64, 64),
)
ppo_path_state = {k.replace('path_encoder.', ''): v for k, v in model_state.items() if k.startswith('path_encoder.')}
ppo_path_encoder.load_state_dict(ppo_path_state)
ppo_path_encoder.eval()
print("✓ PPO Path encoder: 5→64→64")

# Start Stonefish
print("\n[4/5] 启动Stonefish...")
process = subprocess.Popen(
    [STONEFISH_BIN, MESH_FILE],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
)

# Initialize
process.stdin.write("0 0 -2 0 1.5 0 0 0 0 0\n")
process.stdin.flush()
for _ in range(50):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        break

# Get first state and run inference
print("\n[5/5] 完整策略推理...")
process.stdin.write("0.0 0.0 0.0\n")
process.stdin.flush()

for _ in range(10):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        fields = line.split()
        x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
        roll, pitch, yaw = float(fields[5]), float(fields[6]), float(fields[7])
        u, v, w = float(fields[8]), float(fields[9]), float(fields[10])
        p, q, r = float(fields[11]), float(fields[12]), float(fields[13])
        break

print(f"  Position: [{x:.2f}, {y:.2f}, {z:.2f}]")
print(f"  Velocity: [{u:.2f}, {v:.2f}, {w:.2f}]")

# Build 20D state
target_heading, target_pitch, target_speed = 0.0, 0.0, 1.5
heading_error = target_heading - yaw
pitch_error = target_pitch - pitch
speed_error = target_speed - u
progress = x / 50.0
remaining = 1.0 - progress

state_20d = torch.tensor([
    x, y, z, roll, pitch, yaw, p, q, r, u, v, w,
    target_heading, target_pitch, target_speed,
    heading_error, pitch_error, speed_error,
    progress, remaining,
], dtype=torch.float32)

# Path features
position_t = torch.tensor([x, y, z], dtype=torch.float32)
attitude_t = torch.tensor([roll, pitch, yaw], dtype=torch.float32)
path_8d = build_path_features_s1(position_t, attitude_t)
path_5d = path_8d[:5]

print(f"  Path: h_error={path_8d[0]:.3f}m, v_error={path_8d[1]:.3f}m, progress={path_8d[4]:.3f}")

# BC inference
bc_z = bc_encoder(state_20d.unsqueeze(0))
bc_path = bc_path_encoder(path_5d.unsqueeze(0))
command = torch.tensor([target_heading, target_pitch, target_speed], dtype=torch.float32)
bc_input = torch.cat([bc_z.squeeze(0), command, bc_path.squeeze(0), torch.zeros(4)], dim=0)

with torch.no_grad():
    bc_action = bc_actor(bc_input.unsqueeze(0)).squeeze(0)

print(f"\n  BC基策略输出:")
print(f"    Heading: {bc_action[0].item():.2f}")
print(f"    Pitch:   {bc_action[1].item():.2f}")
print(f"    Thrust:  {bc_action[2].item():.2f} RPM")

# PPO residual inference
ppo_z = ppo_encoder(state_20d.unsqueeze(0))
ppo_path = ppo_path_encoder(path_5d.unsqueeze(0))
ppo_input = torch.cat([ppo_z.squeeze(0), command, ppo_path.squeeze(0), torch.zeros(4)], dim=0)

with torch.no_grad():
    ppo_residual = ppo_actor(ppo_input.unsqueeze(0)).squeeze(0)

print(f"\n  PPO残差输出:")
print(f"    Heading: {ppo_residual[0].item():.2f}")
print(f"    Pitch:   {ppo_residual[1].item():.2f}")
print(f"    Thrust:  {ppo_residual[2].item():.2f} RPM")

# Final action
final_action = bc_action + ppo_residual
rpm_heading = final_action[0].item()
rpm_pitch = final_action[1].item()
rpm_thrust = final_action[2].item()

print(f"\n  最终action (BC + PPO):")
print(f"    Heading: {rpm_heading:.2f} RPM")
print(f"    Pitch:   {rpm_pitch:.2f} RPM")
print(f"    Thrust:  {rpm_thrust:.2f} RPM")

# Run 30 steps
print("\n运行30步验证...")
positions = [x]

for step in range(30):
    cmd = f"{rpm_heading} {rpm_pitch} {rpm_thrust}\n"
    process.stdin.write(cmd)
    process.stdin.flush()
    
    for _ in range(10):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            fields = line.split()
            x_new = float(fields[2])
            positions.append(x_new)
            if step % 10 == 0:
                print(f"  Step {step}: x={x_new:.2f}m")
            break

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# Summary
distance = positions[-1] - positions[0]
time_s = 30 * 0.02
speed_mps = distance / time_s

print(f"\n{'='*80}")
print(f"✓ 30步移动距离: {distance:.2f}m")
print(f"✓ 时间: {time_s:.2f}s")
print(f"✓ 平均速度: {speed_mps:.2f} m/s")
print(f"✓ 目标速度: 1.5 m/s")

if abs(speed_mps - 1.5) < 0.3 and distance > 0.5:
    print("✅ BC + PPO完整策略工作正常!")
    sys.exit(0)
else:
    print("⚠️ 性能不符合预期")
    sys.exit(1)
