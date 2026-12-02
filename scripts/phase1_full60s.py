#!/usr/bin/env python3
"""Phase 1 Smoke: 完整60秒评估（固定控制策略）

验证目标：
1. 完整60秒episode (3000步 × 0.02s)
2. 生成summary.json
3. 验证Gate: 无NaN/崩溃, completion > 0.3
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1_smoke/phase1_full60s")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

result = {
    "status": "FAIL",
    "phase": "Phase 1 Full 60s",
    "config": "fixed_control",
    "scenario": "S1_simple",
    "duration_target_s": 60.0,
}

print("=" * 60)
print("Phase 1 Smoke: 完整60秒评估")
print("=" * 60)

try:
    # 启动Stonefish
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
    
    # 发送初始化: S1起点[0,0,-2m]
    print("\n[2/4] 初始化S1场景...")
    init_line = "0 0 -2 0 1.5 0 0 0 0 0\n"
    process.stdin.write(init_line)
    process.stdin.flush()
    
    # 跳过INFO，读取初始TRACE
    for _ in range(50):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            print(f"✅ 初始状态: t=0s, pos=[0,0,-2]")
            break
    
    # 运行3000步 (60秒)
    print("\n[3/4] 运行3000步 (60秒)...")
    traces = []
    num_steps = 3000
    
    for step in range(num_steps):
        # 固定控制：直线前进720 RPM
        process.stdin.write("0.0 0.0 720.0\n")
        process.stdin.flush()
        
        # 读取TRACE
        for _ in range(10):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                fields = line.split()
                t = float(fields[1])
                x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                traces.append({"t": t, "x": x, "y": y, "z": z})
                
                if step % 500 == 0:
                    print(f"  Step {step}: t={t:.1f}s, x={x:.1f}m")
                break
    
    process.stdin.close()
    process.terminate()
    process.wait(timeout=5)
    
    # 分析结果
    print("\n[4/4] 分析结果...")
    if len(traces) == num_steps:
        print(f"✅ 收集到{len(traces)}个TRACE")
        
        final_t = traces[-1]["t"]
        final_x = traces[-1]["x"]
        
        # Gate检查
        has_nan = any(math.isnan(t["x"]) or math.isnan(t["y"]) or math.isnan(t["z"]) for t in traces)
        
        # 简单completion计算：x > 10m算完成（S1目标是前进）
        completion = 1.0 if final_x > 10.0 else 0.0
        
        print(f"✅ 最终时间: {final_t:.1f}s")
        print(f"✅ 最终位置: x={final_x:.1f}m")
        print(f"✅ NaN检查: {'无NaN' if not has_nan else '有NaN'}")
        print(f"✅ Completion: {completion:.1%}")
        
        # Gate判定
        gate_pass = (not has_nan) and (completion > 0.3)
        
        result["status"] = "PASS" if gate_pass else "DIAGNOSTIC"
        result["steps_completed"] = len(traces)
        result["final_time_s"] = final_t
        result["final_x_m"] = final_x
        result["has_nan"] = has_nan
        result["completion"] = completion
        result["gate_pass"] = gate_pass
        
        # 保存summary
        summary = {
            "config": "fixed_control",
            "scenario": "S1_simple",
            "seed": 42001,
            "duration_s": final_t,
            "steps": len(traces),
            "completion": completion,
            "has_nan": has_nan,
            "final_position_m": {"x": final_x, "y": traces[-1]["y"], "z": traces[-1]["z"]},
        }
        
        with open(OUTPUT_DIR / "summary.json", "w") as f:
            json.dump(summary, f, indent=2)
        
        print("\n" + "=" * 60)
        if gate_pass:
            print("✅ Phase 1 Gate: PASS")
        else:
            print("⚠️ Phase 1 Gate: DIAGNOSTIC")
        print("=" * 60)
    else:
        print(f"⚠️ 只收集到{len(traces)}个TRACE")
        result["steps_completed"] = len(traces)

except Exception as e:
    print(f"\n❌ 测试失败: {e}")
    import traceback
    result["error"] = str(e)
    result["traceback"] = traceback.format_exc()
    
    if 'process' in locals():
        process.kill()
    
    sys.exit(1)

finally:
    # 保存结果
    with open(OUTPUT_DIR / "result.json", "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n结果已保存: {OUTPUT_DIR}/")

sys.exit(0 if result.get("gate_pass") else 1)
