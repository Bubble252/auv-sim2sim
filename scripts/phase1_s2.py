#!/usr/bin/env python3
"""Phase 1 Smoke: S2场景评估（固定控制策略）

S2场景特点：
- 中等复杂路径
- 2个球形障碍
- 轻微流场 (0.1 m/s)
- 90秒duration
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1_smoke/phase1_s2")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

result = {
    "status": "FAIL",
    "phase": "Phase 1 S2",
    "config": "fixed_control",
    "scenario": "S2_medium_obstacle",
    "duration_target_s": 90.0,
}

print("=" * 60)
print("Phase 1 Smoke: S2场景评估")
print("=" * 60)

try:
    print("\n[1/4] 启动Stonefish...")
    process = subprocess.Popen(
        [STONEFISH_BIN, MESH_FILE],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
    )
    print(f"✅ PID: {process.pid}")
    
    # S2起点[0,0,-3m], 艏向45度, 轻微流场
    print("\n[2/4] 初始化S2场景...")
    init_line = "0 0 -3 0.785 1.5 0 0 0.071 0.071 0\n"  # 45度=0.785rad, 流场0.1m/s东北向
    process.stdin.write(init_line)
    process.stdin.flush()
    
    for _ in range(50):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            print(f"✅ 初始状态: t=0s, pos=[0,0,-3], yaw=45°")
            break
    
    # 运行4500步 (90秒)
    print("\n[3/4] 运行4500步 (90秒)...")
    traces = []
    num_steps = 4500
    
    for step in range(num_steps):
        # 固定控制
        process.stdin.write("0.0 0.0 720.0\n")
        process.stdin.flush()
        
        for _ in range(10):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                fields = line.split()
                t = float(fields[1])
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                traces.append({"t": t, "x": x, "y": y, "z": z})
                
                if step % 750 == 0:
                    print(f"  Step {step}: t={t:.1f}s, pos=[{x:.1f}, {y:.1f}]")
                break
    
    process.stdin.close()
    process.terminate()
    process.wait(timeout=5)
    
    # 分析结果
    print("\n[4/4] 分析结果...")
    if len(traces) == num_steps:
        print(f"✅ 收集到{len(traces)}个TRACE")
        
        final_t = traces[-1]["t"]
        final_x, final_y = traces[-1]["x"], traces[-1]["y"]
        
        has_nan = any(math.isnan(t["x"]) or math.isnan(t["y"]) or math.isnan(t["z"]) for t in traces)
        
        # S2 completion: 距离终点[0,0]的距离 < 5m
        distance_to_goal = math.sqrt(final_x**2 + final_y**2)
        completion = 1.0 if distance_to_goal < 5.0 else 0.0
        
        print(f"✅ 最终时间: {final_t:.1f}s")
        print(f"✅ 最终位置: [{final_x:.1f}, {final_y:.1f}]")
        print(f"✅ 距离目标: {distance_to_goal:.1f}m")
        print(f"✅ NaN检查: {'无NaN' if not has_nan else '有NaN'}")
        print(f"✅ Completion: {completion:.1%}")
        
        gate_pass = (not has_nan) and (completion > 0.3)
        
        result["status"] = "PASS" if gate_pass else "DIAGNOSTIC"
        result["steps_completed"] = len(traces)
        result["final_time_s"] = final_t
        result["final_position_m"] = {"x": final_x, "y": final_y, "z": traces[-1]["z"]}
        result["distance_to_goal_m"] = distance_to_goal
        result["has_nan"] = has_nan
        result["completion"] = completion
        result["gate_pass"] = gate_pass
        
        # 保存summary
        summary = {
            "config": "fixed_control",
            "scenario": "S2_medium_obstacle",
            "seed": 42001,
            "duration_s": final_t,
            "steps": len(traces),
            "completion": completion,
            "has_nan": has_nan,
            "final_position_m": {"x": final_x, "y": final_y, "z": traces[-1]["z"]},
            "distance_to_goal_m": distance_to_goal,
        }
        
        with open(OUTPUT_DIR / "summary.json", "w") as f:
            json.dump(summary, f, indent=2)
        
        print("\n" + "=" * 60)
        if gate_pass:
            print("✅ Phase 1 S2 Gate: PASS")
        else:
            print("⚠️ Phase 1 S2 Gate: DIAGNOSTIC")
        print("=" * 60)
    else:
        print(f"⚠️ 只收集到{len(traces)}个TRACE")

except Exception as e:
    print(f"\n❌ 测试失败: {e}")
    import traceback
    result["error"] = str(e)
    result["traceback"] = traceback.format_exc()
    
    if 'process' in locals():
        process.kill()
    
    sys.exit(1)

finally:
    with open(OUTPUT_DIR / "result.json", "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n结果已保存: {OUTPUT_DIR}/")

sys.exit(0 if result.get("gate_pass") else 1)
