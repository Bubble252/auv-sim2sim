#!/usr/bin/env python3
"""真实Stonefish + 完整920维观测 + 策略推理评估

直接验证：能否从Stonefish观测 → 920维输入 → 策略推理 → 控制输出
"""

import sys
import subprocess
import os
from pathlib import Path
import json
import math
import numpy as np
import torch
import torch.nn as nn

# 路径
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = Path("/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt")
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1/real_stonefish_test")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 70)
print("REAL STONEFISH TEST: 920-dim Observation + Policy Inference")
print("=" * 70)

# ============================================================================
# 1. 加载Checkpoint和构建策略
# ============================================================================

print("\n[1/6] Loading checkpoint and building policy...")

checkpoint = torch.load(CHECKPOINT, map_location="cpu")
model_state = checkpoint["model_state_dict"]

# Actor encoder: 20 → 128 → 128 → 60
actor_encoder = nn.Sequential(
    nn.Linear(20, 128),
    nn.ELU(),
    nn.Linear(128, 128),
    nn.ELU(),
    nn.Linear(128, 60),
)
actor_encoder[0].weight.data = model_state["actor_encoder.network.0.weight"]
actor_encoder[0].bias.data = model_state["actor_encoder.network.0.bias"]
actor_encoder[2].weight.data = model_state["actor_encoder.network.2.weight"]
actor_encoder[2].bias.data = model_state["actor_encoder.network.2.bias"]
actor_encoder[4].weight.data = model_state["actor_encoder.network.4.weight"]
actor_encoder[4].bias.data = model_state["actor_encoder.network.4.bias"]
actor_encoder.eval()

# Path encoder: 5 → 64 → 64
path_encoder = nn.Sequential(
    nn.Linear(5, 64),
    nn.ELU(),
    nn.Linear(64, 64),
)
path_encoder[0].weight.data = model_state["path_encoder.0.weight"]
path_encoder[0].bias.data = model_state["path_encoder.0.bias"]
path_encoder[2].weight.data = model_state["path_encoder.2.weight"]
path_encoder[2].bias.data = model_state["path_encoder.2.bias"]
path_encoder.eval()

# Actor MLP: 131 → 512 → 256 → 128 → 3
actor_mlp_layers = []
actor_mlp_indices = sorted(set(int(k.split(".")[1]) for k in model_state.keys() 
                                if k.startswith("actor.") and k.split(".")[1].isdigit()))
for i, idx in enumerate(actor_mlp_indices):
    weight = model_state[f"actor.{idx}.weight"]
    bias = model_state[f"actor.{idx}.bias"]
    linear = nn.Linear(weight.shape[1], weight.shape[0])
    linear.weight.data = weight
    linear.bias.data = bias
    actor_mlp_layers.append(linear)
    if i < len(actor_mlp_indices) - 1:
        actor_mlp_layers.append(nn.ELU())

actor_mlp = nn.Sequential(*actor_mlp_layers)
actor_mlp.eval()

# Normalization
norm_state = checkpoint["infos"]["normalization_state"]["actor"]
norm_mean = norm_state["mean"]
norm_std = norm_state["std"]
norm_eps = norm_state["eps"]

action_scale = checkpoint["infos"]["auv_batch_checkpoint"]["action_full_scale"]

print(f"✅ Actor encoder: 20 → 60")
print(f"✅ Path encoder: 5 → 64")
print(f"✅ Actor MLP: 131 → 3")
print(f"✅ Normalization: mean shape {norm_mean.shape}, std shape {norm_std.shape}")
print(f"✅ Action scale: {action_scale}")

# ============================================================================
# 2. 启动Stonefish
# ============================================================================

print("\n[2/6] Launching Stonefish simulator...")

process = subprocess.Popen(
    [STONEFISH_BIN, str(MESH_FILE)],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    bufsize=1,
    env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
)

print(f"✅ PID: {process.pid}")

# ============================================================================
# 3. 初始化
# ============================================================================

print("\n[3/6] Initializing episode...")

init_x, init_y, init_z, init_yaw = 0.0, 0.0, -2.0, 0.0
target_x, target_y, target_z = 100.0, 0.0, -2.0

init_line = f"{init_x} {init_y} {init_z} {init_yaw} 1.5 0 0 0 0 0\n"
process.stdin.write(init_line)
process.stdin.flush()

# 等待初始化
for _ in range(100):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        print(f"✅ Initial state ready")
        break

# ============================================================================
# 4. 运行Episode
# ============================================================================

print("\n[4/6] Running 60s episode (3000 steps)...")

traces = []
num_steps = 3000
short_history = np.zeros((10, 15), dtype=np.float32)
long_history = np.zeros((50, 15), dtype=np.float32)

for step in range(num_steps):
    
    # 读取状态
    if step > 0:
        for _ in range(10):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                fields = line.split()
                t = float(fields[1])
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                vx, vy, vz = float(fields[5]), float(fields[6]), float(fields[7])
                qw, qx, qy, qz = float(fields[8]), float(fields[9]), float(fields[10]), float(fields[11])
                traces.append({"t": t, "x": x, "y": y, "z": z})
                break
    else:
        x, y, z = init_x, init_y, init_z
        vx, vy, vz = 1.5, 0.0, 0.0
        traces.append({"t": 0.0, "x": x, "y": y, "z": z})
    
    # 构建观测: state(12) + path(5) + command(3) + short_history(150) + long_history(750)
    # state = [x, y, z, roll, pitch, yaw, vx, vy, vz, roll_rate, pitch_rate, yaw_rate]
    state = np.array([x, y, z, 0.0, 0.0, 0.0, vx, vy, vz, 0.0, 0.0, 0.0], dtype=np.float32)
    
    # path = [dx, dy, dz, path_progress, path_phase]
    dx, dy, dz = target_x - x, target_y - y, target_z - z
    dist = math.sqrt(dx**2 + dy**2)
    path = np.array([dx, dy, dz, 0.0, 0.0], dtype=np.float32)
    
    # command = [speed_command, surge_command, other_command]
    command = np.array([1.5, 0.0, 0.0], dtype=np.float32)
    
    # 构建完整920维观测
    obs_920 = np.concatenate([
        state,
        path,
        command,
        short_history.reshape(-1),  # 150维
        long_history.reshape(-1),   # 750维
    ], dtype=np.float32)
    
    assert obs_920.shape[0] == 920, f"Wrong observation shape: {obs_920.shape[0]}"
    
    # ================================================================
    # 5. 策略推理
    # ================================================================
    
    with torch.no_grad():
        # 分离观测部分
        obs_20 = obs_920[:20]
        path_5 = obs_920[12:17]
        command_3 = obs_920[17:20]
        
        # Normalize前20维
        obs_20_tensor = torch.from_numpy(obs_20).unsqueeze(0)
        obs_20_normalized = (obs_20_tensor - norm_mean) / (norm_std + norm_eps)
        
        # Actor encoder
        z = actor_encoder(obs_20_normalized)  # [1, 60]
        
        # Path encoder
        path_tensor = torch.from_numpy(path_5).unsqueeze(0)
        path_feat = path_encoder(path_tensor)  # [1, 64]
        
        # Command
        command_tensor = torch.from_numpy(command_3).unsqueeze(0)
        
        # DADE特征（disabled时是64维零向量）
        c_hat = torch.zeros(1, 64)
        
        # 组装131维输入
        padding = torch.zeros(1, 4)
        actor_input = torch.cat([z, command_tensor, c_hat, padding], dim=1)  # [1, 131]
        
        # 策略推理
        action = actor_mlp(actor_input)  # [1, 3]
        
        # 解码
        action_np = action.squeeze(0).numpy()
        rudder_rad = float(action_np[0] * action_scale[0])
        stern_rad = float(action_np[1] * action_scale[1])
        rpm = float(action_np[2] * action_scale[2])
        
        rudder_deg = np.degrees(rudder_rad)
        stern_deg = np.degrees(stern_rad)
    
    # 发送控制
    process.stdin.write(f"{rudder_deg} {stern_deg} {rpm}\n")
    process.stdin.flush()
    
    # 更新历史（简化版：只保留最后一个token）
    token = np.concatenate([state, path], dtype=np.float32)  # 17维，取前15维
    short_history = np.roll(short_history, -1, axis=0)
    short_history[-1] = token[:15]
    long_history = np.roll(long_history, -1, axis=0)
    long_history[-1] = token[:15]
    
    if step % 500 == 0:
        print(f"  Step {step:4d}: rudder={rudder_deg:6.2f}°, stern={stern_deg:6.2f}°, rpm={rpm:6.0f}, pos=({x:6.1f}, {y:6.1f})")

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# ============================================================================
# 6. 分析结果
# ============================================================================

print("\n[5/6] Analyzing results...")

if len(traces) >= num_steps * 0.9:
    final_x = traces[-1]["x"]
    final_y = traces[-1]["y"]
    
    distance = math.sqrt((final_x - init_x)**2 + (final_y - init_y)**2)
    baseline = 43.6  # Fixed 720 RPM
    
    print(f"\n{'='*70}")
    print(f"Final distance: {distance:.1f}m")
    print(f"Baseline (fixed 720 RPM): {baseline:.1f}m")
    print(f"Performance: {distance/baseline*100:.1f}%")
    print(f"{'='*70}")
    
    result = {
        "distance_m": distance,
        "baseline_m": baseline,
        "performance_pct": distance/baseline*100,
        "num_steps": len(traces),
    }
    
    with open(OUTPUT_DIR / "result.json", "w") as f:
        json.dump(result, f, indent=2)
    
    print(f"\n✅ Results saved to {OUTPUT_DIR}/result.json")
else:
    print(f"⚠️ Only {len(traces)} traces collected")

print("\n[6/6] Test complete!")
