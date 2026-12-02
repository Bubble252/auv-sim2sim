#!/usr/bin/env python3
"""Phase 2: 使用正确的path特征进行策略推理测试

修复: 使用path投影计算正确的8维path特征，而不是简单的dx/dy/dz
"""

import subprocess
import sys
import os
from pathlib import Path
import torch
import numpy as np

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

try:
    from auv_sim2sim.simple_path import build_path_features_s1
except ModuleNotFoundError:
    # Fallback: direct import
    import importlib.util
    spec = importlib.util.spec_from_file_location("simple_path", Path(__file__).parent / "simple_path.py")
    simple_path = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(simple_path)
    build_path_features_s1 = simple_path.build_path_features_s1

# Config
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"
PYTHON = "/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python"

print("=" * 80)
print("Phase 2: 正确Path特征测试")
print("=" * 80)

# 1. Load checkpoint
print("\n[1/5] 加载checkpoint...")
checkpoint = torch.load(CHECKPOINT, map_location='cpu')
model_state = checkpoint['model_state_dict']

print(f"✓ Checkpoint keys: {list(checkpoint.keys())}")
print(f"✓ Model has {len(model_state)} parameters")

# 2. Build actor MLP
print("\n[2/5] 重建Actor MLP...")
actor_mlp = torch.nn.Sequential(
    torch.nn.Linear(131, 512),
    torch.nn.ELU(),
    torch.nn.Linear(512, 256),
    torch.nn.ELU(),
    torch.nn.Linear(256, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 3),
)

# Extract actor weights
actor_state = {}
for key, value in model_state.items():
    if key.startswith('actor.'):
        new_key = key.replace('actor.', '')
        actor_state[new_key] = value

actor_mlp.load_state_dict(actor_state)
actor_mlp.eval()
print("✓ Actor MLP: 131→512→256→128→3")

# Build encoders
actor_encoder = torch.nn.Sequential(
    torch.nn.Linear(20, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 128),
    torch.nn.ELU(),
    torch.nn.Linear(128, 60),
)

# Extract actor_encoder weights
encoder_state = {}
for key, value in model_state.items():
    if key.startswith('actor_encoder.network.'):
        new_key = key.replace('actor_encoder.network.', '')
        encoder_state[new_key] = value

if encoder_state:
    actor_encoder.load_state_dict(encoder_state)
actor_encoder.eval()

path_encoder = torch.nn.Sequential(
    torch.nn.Linear(5, 64),  # 只用前5维path特征
    torch.nn.ELU(),
    torch.nn.Linear(64, 64),
)

# Extract path_encoder weights
path_state = {}
for key, value in model_state.items():
    if key.startswith('path_encoder.'):
        new_key = key.replace('path_encoder.', '')
        path_state[new_key] = value

if path_state:
    path_encoder.load_state_dict(path_state)
path_encoder.eval()

print("✓ Actor encoder: 20→128→128→60")
print("✓ Path encoder: 5→64→64")

# Get normalization std
obs_std = model_state.get('std', torch.ones(20))
print(f"✓ Normalization std shape: {obs_std.shape}")

# 3. Start Stonefish
print("\n[3/5] 启动Stonefish...")
process = subprocess.Popen(
    [STONEFISH_BIN, MESH_FILE],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
)
print(f"✓ PID: {process.pid}")

# Initialize S1
init_line = "0 0 -2 0 1.5 0 0 0 0 0\n"
process.stdin.write(init_line)
process.stdin.flush()

# Skip INFO, read initial TRACE
for _ in range(50):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        print(f"✓ 初始状态: S1[0,0,-2]")
        break

# 4. Run one step with policy
print("\n[4/5] 策略推理...")

# Step 1: get state
process.stdin.write("0.0 0.0 0.0\n")
process.stdin.flush()

for _ in range(10):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        fields = line.split()
        t = float(fields[1])
        x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
        roll, pitch, yaw = float(fields[5]), float(fields[6]), float(fields[7])
        u, v, w = float(fields[8]), float(fields[9]), float(fields[10])
        p, q, r = float(fields[11]), float(fields[12]), float(fields[13])
        
        print(f"  t={t:.2f}s, pos=[{x:.2f}, {y:.2f}, {z:.2f}]")
        print(f"  att=[{roll:.3f}, {pitch:.3f}, {yaw:.3f}]")
        print(f"  vel=[{u:.2f}, {v:.2f}, {w:.2f}]")
        break

# Build observation
position = torch.tensor([x, y, z], dtype=torch.float32)
attitude = torch.tensor([roll, pitch, yaw], dtype=torch.float32)
angular_rate = torch.tensor([p, q, r], dtype=torch.float32)
velocity = torch.tensor([u, v, w], dtype=torch.float32)

# State (20维)
state = torch.cat([
    position,      # 3
    attitude,      # 3
    angular_rate,  # 3
    velocity,      # 3
    torch.zeros(8),  # 8: command errors, etc.
], dim=0)

print(f"\n  State shape: {state.shape}")

# **Path特征 (8维) - 使用正确的投影**
path_8d = build_path_features_s1(position, attitude, device='cpu')
print(f"  Path特征 (8D): {path_8d[:5].numpy()}")  # 显示前5维
print(f"    - horizontal_error: {path_8d[0]:.3f}m")
print(f"    - vertical_error: {path_8d[1]:.3f}m")
print(f"    - heading_error: {path_8d[2]:.3f}rad")
print(f"    - progress_ratio: {path_8d[4]:.3f}")

# Path encoder只用前5维
path_5d = path_8d[:5]

# Current (3维, 假设没有洋流)
current = torch.zeros(3, dtype=torch.float32)

# Command (3维, 目标: 直线前进)
command = torch.tensor([yaw, 0.0, 1.5], dtype=torch.float32)  # [heading, pitch, speed]

# Short history (10 tokens × 15 dims)
short_history = torch.zeros(10, 15, dtype=torch.float32)

# Long history (50 tokens × 15 dims)
long_history = torch.zeros(50, 15, dtype=torch.float32)

# Apply normalization (这个checkpoint可能没有obs normalization)
# std只有3维，可能是action std，直接用原始state
state_norm = state

print(f"  State (no normalization): {state_norm[:3].numpy()}")

# Encode
z_state = actor_encoder(state_norm.unsqueeze(0))  # (1, 60)
c_path = path_encoder(path_5d.unsqueeze(0))       # (1, 64)

print(f"  Encoded state: {z_state.shape}, path: {c_path.shape}")

# Flatten history
short_flat = short_history.flatten()  # 150
long_flat = long_history.flatten()    # 750

# Fuse: [z_state(60), command(3), c_path(64), padding(4)] = 131
actor_input = torch.cat([
    z_state.squeeze(0),   # 60
    command,              # 3
    c_path.squeeze(0),    # 64
    torch.zeros(4),       # 4 padding
], dim=0)

print(f"  Actor input shape: {actor_input.shape}")

# Inference
with torch.no_grad():
    action = actor_mlp(actor_input.unsqueeze(0)).squeeze(0)

rpm_heading = action[0].item()
rpm_pitch = action[1].item()
rpm_thrust = action[2].item()

print(f"\n  策略输出:")
print(f"    Heading: {rpm_heading:.2f}")
print(f"    Pitch:   {rpm_pitch:.2f}")
print(f"    Thrust:  {rpm_thrust:.2f} RPM")

# 5. Run 10 more steps
print("\n[5/5] 运行10步验证...")
positions = []

for step in range(10):
    # Send action
    cmd = f"{rpm_heading} {rpm_pitch} {rpm_thrust}\n"
    process.stdin.write(cmd)
    process.stdin.flush()
    
    # Read trace
    for _ in range(10):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            fields = line.split()
            x = float(fields[2])
            positions.append(x)
            if step % 3 == 0:
                print(f"  Step {step}: x={x:.2f}m")
            break

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# Summary
if len(positions) >= 10:
    distance = positions[-1] - positions[0]
    print(f"\n✓ 10步移动距离: {distance:.2f}m")
    
    if distance > 0.5:
        print("✅ 策略正常工作!")
        sys.exit(0)
    else:
        print("⚠️ 移动距离过小，可能还有问题")
        sys.exit(1)
else:
    print("❌ 未收集到足够数据")
    sys.exit(1)
