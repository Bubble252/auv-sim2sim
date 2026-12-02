#!/usr/bin/env python3
"""最终Stonefish测试 - 使用normalized策略

放弃复杂的encoder组装，直接用之前输出幅度最大的normalized版本
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math
import numpy as np

sys.path.insert(0, "/data/yhx/underwater-robotics/tools")

from policy_normalized import load_normalized_policy
from observation_improved import prepare_observation_with_path

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = Path("/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt")
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1/phase2_final_simple")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 70)
print("FINAL STONEFISH TEST: Normalized Policy (Best Version)")
print("=" * 70)

# 加载normalized策略（之前RPM输出-46的版本）
print("\n[1/4] Loading normalized policy...")
policy = load_normalized_policy(CHECKPOINT, device="cpu")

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

# 初始化
print("\n[3/4] Running 60s episode...")
init_x, init_y, init_z, init_yaw = 0.0, 0.0, -2.0, 0.0
target_position = np.array([100.0, 0.0, -2.0])

init_line = f"{init_x} {init_y} {init_z} {init_yaw} 1.5 0 0 0 0 0\n"
process.stdin.write(init_line)
process.stdin.flush()

for _ in range(100):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        print(f"✅ Initial state ready")
        break

# 运行3000步
traces = []
num_steps = 3000
policy.reset()

for step in range(num_steps):
    if step > 0:
        for _ in range(10):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                fields = line.split()
                t = float(fields[1])
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                vx, vy, vz = float(fields[5]), float(fields[6]), float(fields[7])
                
                state = np.array([x, y, z, 0, 0, 0, vx, vy, vz, 0, 0, 0], dtype=np.float32)
                traces.append({"t": t, "x": x, "y": y, "z": z})
                break
    else:
        state = np.array([init_x, init_y, init_z, 0, 0, 0, 1.5, 0, 0, 0, 0, 0], dtype=np.float32)
        traces.append({"t": 0.0, "x": init_x, "y": init_y, "z": init_z})
    
    # 准备观测
    obs = prepare_observation_with_path(state, target_position, command_speed=1.5)
    
    # 策略推理
    rudder, stern, rpm = policy.forward(obs)
    
    # 发送控制
    process.stdin.write(f"{rudder} {stern} {rpm}\n")
    process.stdin.flush()
    
    if step % 500 == 0:
        print(f"  Step {step}: control=({rudder:.2f}°, {stern:.2f}°, {rpm:.0f}), pos=({state[0]:.1f}, {state[1]:.1f})")

process.stdin.close()
process.terminate()
process.wait(timeout=5)

# 分析结果
print("\n[4/4] FINAL RESULTS...")

if len(traces) >= num_steps * 0.9:
    final_x = traces[-1]["x"]
    final_y = traces[-1]["y"]
    
    distance = math.sqrt((final_x - init_x)**2 + (final_y - init_y)**2)
    
    print(f"\n{'='*70}")
    print(f"Final distance: {distance:.1f}m")
    print(f"Baseline (fixed 720 RPM): 43.6m")
    print(f"Performance: {distance/43.6*100:.1f}%")
    print(f"{'='*70}")
    
    result = {
        "distance_m": distance,
        "baseline_m": 43.6,
        "performance_pct": distance/43.6*100,
    }
    
    with open(OUTPUT_DIR / "final_result.json", "w") as f:
        json.dump(result, f, indent=2)
    
    print(f"\n✅ Test complete")
else:
    print(f"⚠️ Only {len(traces)} traces")
