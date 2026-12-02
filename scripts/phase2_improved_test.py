#!/usr/bin/env python3
"""Phase 2 改进版策略测试 - 使用path+command观测

对比测试：
1. 简化版obs（12维→131维，零填充）
2. 改进版obs（20维→131维，包含path+command）
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math
import numpy as np

sys.path.insert(0, "/data/yhx/underwater-robotics/tools")

from auv_sim2sim_policy_loader import load_simplified_policy
from observation_improved import prepare_observation_with_path

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = Path("/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt")
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1/phase2_improved_test")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 70)
print("Phase 2 Improved Policy Test: Path + Command Observation")
print("=" * 70)

# 加载策略
print("\n[1/4] Loading policy...")
policy = load_simplified_policy(CHECKPOINT, device="cpu")

# 启动Stonefish
print("\n[2/4] Launching Stonefish...")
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

# 初始化S1场景
print("\n[3/4] Running 60s episode with IMPROVED observation...")
init_x, init_y, init_z, init_yaw = 0.0, 0.0, -2.0, 0.0
target_position = np.array([100.0, 0.0, -2.0])  # 目标：前方100m，保持深度

init_line = f"{init_x} {init_y} {init_z} {init_yaw} 1.5 0 0 0 0 0\n"
process.stdin.write(init_line)
process.stdin.flush()

# 跳过INFO
for _ in range(100):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        print(f"✅ Initial state: t=0s, target=(100, 0, -2)")
        break

# 运行3000步（60秒），用改进版观测
traces = []
num_steps = 3000

policy.reset()

for step in range(num_steps):
    # 读取当前状态
    if step > 0:
        for _ in range(10):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                fields = line.split()
                t = float(fields[1])
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                vx, vy, vz = float(fields[5]), float(fields[6]), float(fields[7])
                
                # 组装state（简化：姿态角用零填充）
                state = np.array([x, y, z, 0, 0, 0, vx, vy, vz, 0, 0, 0], dtype=np.float32)
                
                traces.append({
                    "t": t, "x": x, "y": y, "z": z,
                    "vx": vx, "vy": vy, "vz": vz
                })
                break
    else:
        state = np.array([init_x, init_y, init_z, 0, 0, 0, 1.5, 0, 0, 0, 0, 0], dtype=np.float32)
        traces.append({"t": 0.0, "x": init_x, "y": init_y, "z": init_z, "vx": 0, "vy": 0, "vz": 0})
    
    # 准备改进版观测（包含path + command）
    obs = prepare_observation_with_path(state, target_position, command_speed=1.5)
    
    # 策略推理（直接用obs tensor）
    import torch
    obs_tensor = torch.from_numpy(obs).unsqueeze(0).to(policy.device)
    with torch.no_grad():
        action = policy.actor(obs_tensor)
    action_np = action.squeeze(0).cpu().numpy()
    
    # 缩放输出
    rudder_rad = float(action_np[0] * policy.action_scale[0])
    stern_rad = float(action_np[1] * policy.action_scale[1])
    rpm = float(action_np[2] * policy.action_scale[2])
    
    rudder_deg = np.degrees(rudder_rad)
    stern_deg = np.degrees(stern_rad)
    
    # 发送控制
    process.stdin.write(f"{rudder_deg} {stern_deg} {rpm}\n")
    process.stdin.flush()
    
    if step % 500 == 0:
        print(f"  Step {step}: control=({rudder_deg:.2f}°, {stern_deg:.2f}°, {rpm:.0f}), pos=({state[0]:.1f}, {state[1]:.1f})")

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# 分析结果
print("\n[4/4] Analyzing results...")

if len(traces) >= num_steps * 0.9:
    print(f"✅ Collected {len(traces)} traces")
    
    final_t = traces[-1]["t"]
    final_x = traces[-1]["x"]
    final_y = traces[-1]["y"]
    final_z = traces[-1]["z"]
    
    has_nan = any(
        math.isnan(t.get(k, 0)) or math.isinf(t.get(k, 0))
        for t in traces for k in ["x", "y", "z", "vx", "vy", "vz"]
    )
    
    distance_traveled = math.sqrt((final_x - init_x)**2 + (final_y - init_y)**2)
    completion = min(distance_traveled / (60.0 * 1.5), 1.0)
    
    print(f"✅ Final time: {final_t:.1f}s")
    print(f"✅ Final position: ({final_x:.1f}, {final_y:.1f}, {final_z:.1f})")
    print(f"✅ Distance: {distance_traveled:.1f}m")
    print(f"✅ Completion: {completion:.1%}")
    print(f"✅ NaN check: {'PASS' if not has_nan else 'FAIL'}")
    
    # 对比基线
    baseline_distance = 43.6  # Phase 1 固定控制
    simple_policy_distance = 1.3  # 简化obs策略
    
    print(f"\n📊 Performance Comparison:")
    print(f"  Fixed control (720 RPM): {baseline_distance:.1f}m")
    print(f"  Simple obs policy (12D): {simple_policy_distance:.1f}m")
    print(f"  Improved obs policy (20D): {distance_traveled:.1f}m")
    print(f"  Improvement: {(distance_traveled / simple_policy_distance - 1) * 100:.1f}%")
    
    gate_pass = (not has_nan) and (completion > 0.3)
    
    result = {
        "config": "alos_mod5_comp",
        "scenario": "S1_simple",
        "seed": 42001,
        "observation_type": "improved_path_command",
        "observation_dims": 20,
        "steps_completed": len(traces),
        "final_time_s": final_t,
        "distance_traveled_m": distance_traveled,
        "completion": completion,
        "has_nan": has_nan,
        "gate_pass": gate_pass,
        "baseline_distance_m": baseline_distance,
        "improvement_vs_simple": (distance_traveled / simple_policy_distance - 1) * 100,
    }
    
    with open(OUTPUT_DIR / "improved_test_result.json", "w") as f:
        json.dump(result, f, indent=2)
    
    print("\n" + "=" * 70)
    if gate_pass:
        print("✅ Improved Policy Test: PASS")
    else:
        print("⚠️ Improved Policy Test: DIAGNOSTIC")
    print("=" * 70)
    
    sys.exit(0 if gate_pass else 1)
else:
    print(f"⚠️ Only collected {len(traces)} traces")
    sys.exit(1)
