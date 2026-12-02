#!/usr/bin/env python3
"""Phase 2: 简化测试 - 使用合理的20维观测"""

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
print("Phase 2: 简化测试")
print("=" * 80)

# Load checkpoint
print("\n[1/4] 加载checkpoint...")
checkpoint = torch.load(CHECKPOINT, map_location='cpu')
model_state = checkpoint['model_state_dict']

# Build networks
actor_mlp = torch.nn.Sequential(
    torch.nn.Linear(131, 512),
    torch.nn.ELU(),
    torch.nn.Linear(512, 256),
    torch.nn.ELU(),
    torch.nn.Linear(256, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 3),
)

actor_state = {k.replace('actor.', ''): v for k, v in model_state.items() if k.startswith('actor.')}
actor_mlp.load_state_dict(actor_state)
actor_mlp.eval()

actor_encoder = torch.nn.Sequential(
    torch.nn.Linear(20, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 60),
)
encoder_state = {k.replace('actor_encoder.network.', ''): v for k, v in model_state.items() if k.startswith('actor_encoder.network.')}
if encoder_state:
    actor_encoder.load_state_dict(encoder_state)
actor_encoder.eval()

path_encoder = torch.nn.Sequential(
    torch.nn.Linear(5, 64),
    torch.nn.ELU(),
    torch.nn.Linear(64, 64),
)
path_state = {k.replace('path_encoder.', ''): v for k, v in model_state.items() if k.startswith('path_encoder.')}
if path_state:
    path_encoder.load_state_dict(path_state)
path_encoder.eval()

print("✓ Networks loaded")

# Start Stonefish
print("\n[2/4] 启动Stonefish...")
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

# Get first state
print("\n[3/4] 获取状态并推理...")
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
print(f"  Attitude: [{roll:.3f}, {pitch:.3f}, {yaw:.3f}]")

# 构造20维state：
# position(3) + attitude(3) + angular_rate(3) + velocity(3) + 
# target_command(3) + command_error(3) + path_progress(2)
target_heading = 0.0
target_pitch = 0.0
target_speed = 1.5

heading_error = target_heading - yaw
pitch_error = target_pitch - pitch
speed_error = target_speed - u

# Simple path progress
progress = x / 50.0  # 0-1
remaining = 1.0 - progress

state_20d = torch.tensor([
    x, y, z,                    # 0-2: position
    roll, pitch, yaw,           # 3-5: attitude
    p, q, r,                    # 6-8: angular_rate
    u, v, w,                    # 9-11: velocity
    target_heading, target_pitch, target_speed,  # 12-14: target command
    heading_error, pitch_error, speed_error,     # 15-17: command error
    progress, remaining,         # 18-19: path progress
], dtype=torch.float32)

print(f"  State shape: {state_20d.shape}")

# Path features
position_t = torch.tensor([x, y, z], dtype=torch.float32)
attitude_t = torch.tensor([roll, pitch, yaw], dtype=torch.float32)
path_8d = build_path_features_s1(position_t, attitude_t)
path_5d = path_8d[:5]

print(f"  Path features: horizontal_error={path_8d[0]:.3f}m, progress={path_8d[4]:.3f}")

# Encode
z_state = actor_encoder(state_20d.unsqueeze(0))
c_path = path_encoder(path_5d.unsqueeze(0))

# Command
command = torch.tensor([target_heading, target_pitch, target_speed], dtype=torch.float32)

# Fuse
actor_input = torch.cat([
    z_state.squeeze(0),   # 60
    command,              # 3
    c_path.squeeze(0),    # 64
    torch.zeros(4),       # 4 padding
], dim=0)

# Inference
with torch.no_grad():
    action = actor_mlp(actor_input.unsqueeze(0)).squeeze(0)

rpm_heading = action[0].item()
rpm_pitch = action[1].item()
rpm_thrust = action[2].item()

print(f"\n  策略输出:")
print(f"    Heading RPM: {rpm_heading:.2f}")
print(f"    Pitch RPM:   {rpm_pitch:.2f}")
print(f"    Thrust RPM:  {rpm_thrust:.2f}")

# Run 20 steps
print("\n[4/4] 运行20步验证...")
positions = [x]

for step in range(20):
    cmd = f"{rpm_heading} {rpm_pitch} {rpm_thrust}\n"
    process.stdin.write(cmd)
    process.stdin.flush()
    
    for _ in range(10):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            fields = line.split()
            x_new = float(fields[2])
            positions.append(x_new)
            if step % 5 == 0:
                print(f"  Step {step}: x={x_new:.2f}m")
            break

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# Summary
distance = positions[-1] - positions[0]
print(f"\n✓ 20步移动距离: {distance:.2f}m")

if distance > 1.0:
    print("✅ 策略正常工作!")
    sys.exit(0)
else:
    print("⚠️ 移动距离过小")
    sys.exit(1)
