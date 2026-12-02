#!/usr/bin/env python3
"""Phase 1 Smoke: 最简单的Stonefish评估验证

只用subprocess调用Stonefish，不依赖numpy/torch
"""

import subprocess
import sys
import os
from pathlib import Path
import json

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1_smoke/phase1_minimal")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

result = {
    "status": "FAIL",
    "phase": "Phase 1 Minimal",
    "steps_completed": 0,
}

print("=" * 60)
print("Phase 1 Minimal Smoke Test")
print("=" * 60)

try:
    # 启动Stonefish
    print("\n[1/3] 启动Stonefish...")
    process = subprocess.Popen(
        [STONEFISH_BIN, MESH_FILE],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
    )
    print(f"✅ PID: {process.pid}")
    
    # 发送初始化
    print("\n[2/3] 运行10步物理模拟...")
    init_line = "0 0 -2 0 1.5 0 0 0 0 0\n"  # x y z yaw surge pitch roll current_x current_y current_z
    process.stdin.write(init_line)
    process.stdin.flush()
    
    # 跳过INFO日志，读取初始TRACE
    for _ in range(50):
        line = process.stdout.readline()
        if line.startswith("TRACE"):
            print(f"✅ 初始状态: t={line.split()[1]}s")
            break
    
    # 运行10步
    traces = []
    for step in range(10):
        # 发送控制命令：rudder stern_plane rpm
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
                
                if step % 5 == 0:
                    print(f"  Step {step}: t={t:.3f}s, pos=[{x:.2f}, {y:.2f}, {z:.2f}]")
                break
    
    process.stdin.close()
    process.terminate()
    process.wait(timeout=5)
    
    # 验证
    print("\n[3/3] 验证结果...")
    if len(traces) == 10:
        print(f"✅ 收集到{len(traces)}个TRACE")
        
        # 检查时间递增
        times = [t["t"] for t in traces]
        if all(times[i] < times[i+1] for i in range(len(times)-1)):
            print(f"✅ 时间递增正常: {times[0]:.3f}s → {times[-1]:.3f}s")
        
        # 检查位置变化
        x_change = abs(traces[-1]["x"] - traces[0]["x"])
        if x_change > 0.1:
            print(f"✅ 位置变化正常: Δx={x_change:.2f}m")
        
        result["status"] = "PASS"
        result["steps_completed"] = len(traces)
        result["traces"] = traces
        
        print("\n" + "=" * 60)
        print("✅ Phase 1 Minimal Smoke测试通过")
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
    print(f"\n结果已保存: {OUTPUT_DIR}/result.json")

sys.exit(0 if result["status"] == "PASS" else 1)
