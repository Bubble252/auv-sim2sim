#!/usr/bin/env python3
"""Phase 2 Final Test - Normalized策略完整Stonefish评估

最终验证：normalization对策略性能的影响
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
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1/phase2_final_normalized")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 70)
print("Phase 2 FINAL TEST: Normalized Policy on Stonefish")
print("=" * 70)

# 加载带normalization的策略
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
print("\n[3/4] Running 60s episode with NORMALIZED policy...")
init_x, init_y, init_z, init_yaw = 0.0, 0.0, -2.0, 0.0
target_position = np.array([100.0, 0.0, -2.0])

init_line = f"{init_x} {init_y} {init_z} {init_yaw} 1.5 0 0 0 0 0\n"
process.stdin.write(init_line)
process.stdin.flush()

for _ in range(100):
    line = process.stdout.readline()
    if line.startswith("TRACE"):
        print(f"✅ Initial state: t=0s")
        break

# 运行3000步
traces = []
num_steps = 3000
policy.reset()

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
                
                state = np.array([x, y, z, 0, 0, 0, vx, vy, vz, 0, 0, 0], dtype=np.float32)
                traces.append({"t": t, "x": x, "y": y, "z": z, "vx": vx, "vy": vy, "vz": vz})
                break
    else:
        state = np.array([init_x, init_y, init_z, 0, 0, 0, 1.5, 0, 0, 0, 0, 0], dtype=np.float32)
        traces.append({"t": 0.0, "x": init_x, "y": init_y, "z": init_z, "vx": 0, "vy": 0, "vz": 0})
    
    # 准备观测（带path+command）
    obs = prepare_observation_with_path(state, target_position, command_speed=1.5)
    
    # 策略推理（normalized）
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
    
    print(f"\n{'='*70}")
    print(f"✅ Final time: {final_t:.1f}s")
    print(f"✅ Final position: ({final_x:.1f}, {final_y:.1f}, {final_z:.1f})")
    print(f"✅ Distance: {distance_traveled:.1f}m")
    print(f"✅ Completion: {completion:.1%}")
    print(f"✅ NaN check: {'PASS' if not has_nan else 'FAIL'}")
    
    # 完整性能对比
    baseline_fixed = 43.6
    baseline_simple = 1.3
    baseline_improved = 1.3
    
    print(f"\n{'='*70}")
    print("📊 COMPLETE PERFORMANCE COMPARISON:")
    print(f"{'='*70}")
    print(f"  Fixed control (720 RPM):        {baseline_fixed:6.1f}m  [100%]")
    print(f"  Policy w/o normalization:       {baseline_simple:6.1f}m  [{baseline_simple/baseline_fixed*100:5.1f}%]")
    print(f"  Policy w/ path+command:         {baseline_improved:6.1f}m  [{baseline_improved/baseline_fixed*100:5.1f}%]")
    print(f"  Policy NORMALIZED (final):      {distance_traveled:6.1f}m  [{distance_traveled/baseline_fixed*100:5.1f}%]")
    print(f"{'='*70}")
    
    if distance_traveled > baseline_simple:
        improvement = (distance_traveled / baseline_simple - 1) * 100
        print(f"🚀 BREAKTHROUGH: {improvement:.0f}% improvement vs non-normalized!")
    
    gate_pass = (not has_nan) and (completion > 0.3)
    
    result = {
        "config": "alos_mod5_comp",
        "scenario": "S1_simple",
        "seed": 42001,
        "observation_type": "normalized_path_command",
        "normalization": True,
        "steps_completed": len(traces),
        "final_time_s": final_t,
        "distance_traveled_m": distance_traveled,
        "completion": completion,
        "has_nan": has_nan,
        "gate_pass": gate_pass,
        "baseline_fixed_m": baseline_fixed,
        "baseline_simple_m": baseline_simple,
        "improvement_pct": (distance_traveled / baseline_simple - 1) * 100,
    }
    
    with open(OUTPUT_DIR / "final_result.json", "w") as f:
        json.dump(result, f, indent=2)
    
    print(f"\n{'='*70}")
    if gate_pass:
        print("✅ FINAL TEST: PASS")
    else:
        print("⚠️ FINAL TEST: DIAGNOSTIC")
    print(f"{'='*70}\n")
    
    sys.exit(0 if gate_pass else 1)
else:
    print(f"⚠️ Only collected {len(traces)} traces")
    sys.exit(1)
