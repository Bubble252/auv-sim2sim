#!/usr/bin/env python3
"""Phase 1 Evaluation Grid: 多Scenario × 多Seed评估

运行完整的Phase 1 Screen:
- Scenarios: S1 (60s) + S2 (90s) + Held-out (60s)
- Seeds: 3个 (42001, 42002, 42003)
- Control: 固定策略（直线前进720 RPM）
- 目标: 验证Stonefish框架长时间稳定性

Gate检查:
1. 无NaN/Inf
2. Completion > 0.3
3. 无异常崩溃

用法:
  PYTHON=/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python
  $PYTHON scripts/phase1_eval_grid.py --scenario S1 --seed 42001
  $PYTHON scripts/phase1_eval_grid.py --all  # 运行全部30 runs
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math
import argparse
from dataclasses import dataclass
from typing import List, Dict, Any
import time

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
RUNS_DIR = Path("/data/yhx/underwater-robotics/runs/goal1")

# 场景定义
@dataclass
class Scenario:
    name: str
    init_x: float  # 初始位置
    init_y: float
    init_z: float  # 深度（通常负数）
    init_yaw: float  # 初始航向(弧度)
    duration_s: float  # 运行时长
    num_steps: int  # 步数 (dt=0.02s)
    control_strategy: str  # "forward" / "circle" / "figure8"
    description: str

SCENARIOS = {
    "S1": Scenario(
        name="S1_simple",
        init_x=0.0, init_y=0.0, init_z=-2.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        control_strategy="forward",
        description="Simple forward motion at 1.5 m/s, 60s"
    ),
    "S2": Scenario(
        name="S2_moderate",
        init_x=0.0, init_y=0.0, init_z=-3.0, init_yaw=0.0,
        duration_s=90.0, num_steps=4500,
        control_strategy="forward",
        description="Deeper water, longer duration 90s"
    ),
    "held_out": Scenario(
        name="held_out_shallow",
        init_x=0.0, init_y=0.0, init_z=-1.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        control_strategy="forward",
        description="Shallow water hold-out test, 60s"
    ),
}

SEEDS = [42001, 42002, 42003]


def run_stonefish_episode(scenario: Scenario, seed: int, output_dir: Path) -> Dict[str, Any]:
    """运行一个Stonefish episode"""
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    result = {
        "status": "FAIL",
        "scenario": scenario.name,
        "seed": seed,
        "duration_target_s": scenario.duration_s,
        "control_strategy": scenario.control_strategy,
    }
    
    print(f"\n{'='*70}")
    print(f"Running {scenario.name} (seed={seed})")
    print(f"{'='*70}")
    print(f"Config: duration={scenario.duration_s}s, steps={scenario.num_steps}")
    print(f"Init: pos=({scenario.init_x},{scenario.init_y},{scenario.init_z}), yaw={scenario.init_yaw}")
    
    try:
        # 启动Stonefish
        print("[1/4] Launching Stonefish...")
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
        print("[2/4] Initializing scenario...")
        init_line = f"{scenario.init_x} {scenario.init_y} {scenario.init_z} {scenario.init_yaw} 1.5 0 0 0 0 0\n"
        process.stdin.write(init_line)
        process.stdin.flush()
        
        # 跳过INFO日志，读取首个TRACE
        for _ in range(100):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                print(f"✅ Initial state received: t=0s")
                break
        
        # 运行episode
        print(f"[3/4] Running {scenario.num_steps} steps ({scenario.duration_s}s)...")
        traces = []
        
        for step in range(scenario.num_steps):
            # 固定控制：直线前进720 RPM
            process.stdin.write("0.0 0.0 720.0\n")
            process.stdin.flush()
            
            # 读TRACE
            for _ in range(10):
                line = process.stdout.readline()
                if line.startswith("TRACE"):
                    fields = line.split()
                    t = float(fields[1])
                    x, y, z = float(fields[2]), float(fields[3]), float(fields[4])
                    vx, vy, vz = float(fields[5]), float(fields[6]), float(fields[7])
                    traces.append({
                        "t": t, "x": x, "y": y, "z": z,
                        "vx": vx, "vy": vy, "vz": vz
                    })
                    
                    if step % (scenario.num_steps // 5) == 0 and step > 0:
                        print(f"  Step {step}/{scenario.num_steps}: t={t:.1f}s, pos=({x:.1f},{y:.1f},{z:.1f})")
                    break
        
        process.stdin.close()
        process.terminate()
        process.wait(timeout=5)
        
        # 分析结果
        print("[4/4] Analyzing results...")
        
        if len(traces) >= scenario.num_steps * 0.9:  # 至少90%的步数
            print(f"✅ Collected {len(traces)} traces (target: {scenario.num_steps})")
            
            final_t = traces[-1]["t"]
            final_x = traces[-1]["x"]
            final_y = traces[-1]["y"]
            final_z = traces[-1]["z"]
            
            # Gate检查
            has_nan = any(
                math.isnan(t.get(k, 0)) or math.isinf(t.get(k, 0))
                for t in traces for k in ["x", "y", "z", "vx", "vy", "vz"]
            )
            
            # Completion计算：前进距离
            distance_traveled = math.sqrt(
                (final_x - scenario.init_x)**2 + 
                (final_y - scenario.init_y)**2
            )
            completion = min(distance_traveled / (scenario.duration_s * 1.5), 1.0)  # 1.5m/s target
            
            print(f"✅ Final time: {final_t:.1f}s (target: {scenario.duration_s}s)")
            print(f"✅ Final position: ({final_x:.1f}, {final_y:.1f}, {final_z:.1f})")
            print(f"✅ Distance traveled: {distance_traveled:.1f}m")
            print(f"✅ Completion: {completion:.1%}")
            print(f"✅ NaN check: {'PASS' if not has_nan else 'FAIL'}")
            
            gate_pass = (not has_nan) and (completion > 0.3)
            
            result["status"] = "PASS" if gate_pass else "DIAGNOSTIC"
            result["steps_completed"] = len(traces)
            result["final_time_s"] = final_t
            result["distance_traveled_m"] = distance_traveled
            result["completion"] = completion
            result["has_nan"] = has_nan
            result["gate_pass"] = gate_pass
            
            # 保存traces
            traces_file = output_dir / f"{scenario.name}_seed{seed}_traces.jsonl"
            with open(traces_file, "w") as f:
                for trace in traces:
                    f.write(json.dumps(trace) + "\n")
            
            # 保存summary
            summary = {
                "scenario": scenario.name,
                "seed": seed,
                "config": "fixed_control_720rpm",
                "duration_target_s": scenario.duration_s,
                "duration_actual_s": final_t,
                "steps_target": scenario.num_steps,
                "steps_completed": len(traces),
                "distance_traveled_m": distance_traveled,
                "completion": completion,
                "has_nan": has_nan,
                "gate_pass": gate_pass,
                "final_position_m": {"x": final_x, "y": final_y, "z": final_z},
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            
            summary_file = output_dir / f"{scenario.name}_seed{seed}_summary.json"
            with open(summary_file, "w") as f:
                json.dump(summary, f, indent=2)
            
            print(f"\n✅ Results saved to {output_dir}/")
            
        else:
            print(f"⚠️ Only collected {len(traces)} traces (target: {scenario.num_steps})")
            result["steps_completed"] = len(traces)
            result["status"] = "INCOMPLETE"
    
    except Exception as e:
        print(f"\n❌ Episode failed: {e}")
        result["error"] = str(e)
        import traceback
        result["traceback"] = traceback.format_exc()
        
        if 'process' in locals():
            try:
                process.kill()
            except:
                pass
    
    finally:
        # 保存result
        result_file = output_dir / f"{scenario.name}_seed{seed}_result.json"
        with open(result_file, "w") as f:
            json.dump(result, f, indent=2)
    
    return result


def main():
    parser = argparse.ArgumentParser(description="Phase 1 Evaluation Grid")
    parser.add_argument("--scenario", choices=list(SCENARIOS.keys()), default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--all", action="store_true", help="Run all combinations")
    parser.add_argument("--output-dir", type=Path, default=RUNS_DIR / "phase1_grid")
    args = parser.parse_args()
    
    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    # 决定运行哪些组合
    if args.all:
        combinations = [
            (name, seed)
            for name in SCENARIOS.keys()
            for seed in SEEDS
        ]
    elif args.scenario and args.seed:
        combinations = [(args.scenario, args.seed)]
    elif args.scenario:
        combinations = [(args.scenario, seed) for seed in SEEDS]
    else:
        print("Error: specify --scenario and --seed, or use --all")
        sys.exit(1)
    
    print(f"\n{'='*70}")
    print(f"Phase 1 Evaluation Grid")
    print(f"{'='*70}")
    print(f"Running {len(combinations)} combinations:")
    for scenario_name, seed in combinations:
        print(f"  {scenario_name} seed={seed}")
    print(f"Output: {args.output_dir}")
    print(f"{'='*70}\n")
    
    # 运行
    results = []
    for i, (scenario_name, seed) in enumerate(combinations):
        print(f"\n[{i+1}/{len(combinations)}] Running {scenario_name} seed={seed}...")
        
        scenario = SCENARIOS[scenario_name]
        output_subdir = args.output_dir / scenario_name / f"seed{seed}"
        
        result = run_stonefish_episode(scenario, seed, output_subdir)
        results.append(result)
        
        time.sleep(1)  # 冷却时间
    
    # 汇总
    print(f"\n\n{'='*70}")
    print("Phase 1 Evaluation Summary")
    print(f"{'='*70}")
    
    passed = sum(1 for r in results if r.get("gate_pass"))
    total = len(results)
    
    print(f"Gate Results: {passed}/{total} PASS")
    
    for r in results:
        status_icon = "✅" if r.get("gate_pass") else "⚠️"
        print(f"  {status_icon} {r['scenario']} seed={r['seed']}: "
              f"completion={r.get('completion', -1):.1%}, "
              f"distance={r.get('distance_traveled_m', -1):.1f}m")
    
    # 保存汇总
    summary_all = {
        "phase": "Phase 1 Grid Evaluation",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_runs": total,
        "passed": passed,
        "failed": total - passed,
        "results": results,
    }
    
    summary_file = args.output_dir / "grid_summary.json"
    with open(summary_file, "w") as f:
        json.dump(summary_all, f, indent=2)
    
    print(f"\nFull summary: {summary_file}")
    print(f"{'='*70}\n")
    
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
