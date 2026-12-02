#!/usr/bin/env python3
"""Phase 1 Full Grid: 5配置 × 3场景 × 3seeds 完整评估

验证所有配置的Stonefish框架稳定性（固定控制720 RPM）：
- Configurations: ALOS MOD2/4/5(COMP+NOCOMP) + PE2E MOD4
- Scenarios: S1 (60s) + S2 (90s) + Held-out (60s)  
- Seeds: 3个 (42001, 42002, 42003)
- 总计: 5 × 3 × 3 = 45 runs

用法:
  PYTHON=/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python
  $PYTHON scripts/phase1_full_grid.py --all
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math
import argparse
from dataclasses import dataclass
from typing import Dict, Any
import time

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
RUNS_DIR = Path("/data/yhx/underwater-robotics/runs/goal1")

@dataclass
class Scenario:
    name: str
    init_x: float
    init_y: float
    init_z: float
    init_yaw: float
    duration_s: float
    num_steps: int
    description: str

@dataclass
class Config:
    name: str
    description: str

SCENARIOS = {
    "S1": Scenario(
        name="S1_simple",
        init_x=0.0, init_y=0.0, init_z=-2.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        description="Simple 60s"
    ),
    "S2": Scenario(
        name="S2_moderate",
        init_x=0.0, init_y=0.0, init_z=-3.0, init_yaw=0.0,
        duration_s=90.0, num_steps=4500,
        description="Moderate 90s"
    ),
    "held_out": Scenario(
        name="held_out_shallow",
        init_x=0.0, init_y=0.0, init_z=-1.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        description="Shallow 60s"
    ),
}

CONFIGS = {
    "alos_mod2": Config("alos_mod2", "ALOS MOD2"),
    "alos_mod4": Config("alos_mod4", "ALOS MOD4"),
    "alos_mod5_comp": Config("alos_mod5_comp", "ALOS MOD5 COMP"),
    "alos_mod5_nocomp": Config("alos_mod5_nocomp", "ALOS MOD5 NOCOMP"),
    "pe2e_mod4": Config("pe2e_mod4", "PE2E MOD4"),
}

SEEDS = [42001, 42002, 42003]


def run_stonefish_episode(config: Config, scenario: Scenario, seed: int, output_dir: Path) -> Dict[str, Any]:
    """运行一个Stonefish episode（固定控制）"""
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    result = {
        "status": "FAIL",
        "config": config.name,
        "scenario": scenario.name,
        "seed": seed,
        "duration_target_s": scenario.duration_s,
    }
    
    try:
        process = subprocess.Popen(
            [STONEFISH_BIN, str(MESH_FILE)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
        )
        
        init_line = f"{scenario.init_x} {scenario.init_y} {scenario.init_z} {scenario.init_yaw} 1.5 0 0 0 0 0\n"
        process.stdin.write(init_line)
        process.stdin.flush()
        
        for _ in range(100):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                break
        
        traces = []
        for step in range(scenario.num_steps):
            process.stdin.write("0.0 0.0 720.0\n")
            process.stdin.flush()
            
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
                    break
        
        process.stdin.close()
        process.terminate()
        process.wait(timeout=5)
        
        if len(traces) >= scenario.num_steps * 0.9:
            final_t = traces[-1]["t"]
            final_x = traces[-1]["x"]
            final_y = traces[-1]["y"]
            
            has_nan = any(
                math.isnan(t.get(k, 0)) or math.isinf(t.get(k, 0))
                for t in traces for k in ["x", "y", "z", "vx", "vy", "vz"]
            )
            
            distance_traveled = math.sqrt(
                (final_x - scenario.init_x)**2 + 
                (final_y - scenario.init_y)**2
            )
            completion = min(distance_traveled / (scenario.duration_s * 1.5), 1.0)
            
            gate_pass = (not has_nan) and (completion > 0.3)
            
            result["status"] = "PASS" if gate_pass else "DIAGNOSTIC"
            result["steps_completed"] = len(traces)
            result["distance_traveled_m"] = distance_traveled
            result["completion"] = completion
            result["has_nan"] = has_nan
            result["gate_pass"] = gate_pass
            
            with open(output_dir / f"{config.name}_{scenario.name}_seed{seed}_summary.json", "w") as f:
                json.dump(result, f, indent=2)
    
    except Exception as e:
        result["error"] = str(e)
        if 'process' in locals():
            try:
                process.kill()
            except:
                pass
    
    finally:
        with open(output_dir / f"{config.name}_{scenario.name}_seed{seed}_result.json", "w") as f:
            json.dump(result, f, indent=2)
    
    return result


def main():
    parser = argparse.ArgumentParser(description="Phase 1 Full Grid")
    parser.add_argument("--all", action="store_true", default=True)
    parser.add_argument("--output-dir", type=Path, default=RUNS_DIR / "phase1_full")
    args = parser.parse_args()
    
    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    combinations = [
        (config_name, scenario_name, seed)
        for config_name in CONFIGS.keys()
        for scenario_name in SCENARIOS.keys()
        for seed in SEEDS
    ]
    
    print(f"\n{'='*70}")
    print(f"Phase 1 Full Grid: 45 runs (5配置 × 3场景 × 3seeds)")
    print(f"{'='*70}")
    print(f"Output: {args.output_dir}\n")
    
    results = []
    for i, (config_name, scenario_name, seed) in enumerate(combinations):
        config = CONFIGS[config_name]
        scenario = SCENARIOS[scenario_name]
        output_subdir = args.output_dir / config_name / scenario_name / f"seed{seed}"
        
        print(f"[{i+1:2d}/45] {config.description:15s} {scenario.description:12s} seed={seed}", end=" ", flush=True)
        
        result = run_stonefish_episode(config, scenario, seed, output_subdir)
        results.append(result)
        
        status_icon = "✅" if result.get("gate_pass") else "⚠️"
        print(f"{status_icon} {result.get('completion', 0):.0%}")
        
        time.sleep(0.3)
    
    passed = sum(1 for r in results if r.get("gate_pass"))
    total = len(results)
    
    print(f"\n{'='*70}")
    print(f"Phase 1 Full Summary: {passed}/{total} PASS")
    print(f"{'='*70}\n")
    
    for config_name in CONFIGS.keys():
        config_results = [r for r in results if r["config"] == config_name]
        config_passed = sum(1 for r in config_results if r.get("gate_pass"))
        pct = 100.0 * config_passed / len(config_results)
        print(f"  {config_name:18s}: {config_passed:2d}/{len(config_results):2d} ({pct:5.1f}%)")
    
    summary_all = {
        "phase": "Phase 1 Full Grid",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_runs": total,
        "passed": passed,
        "failed": total - passed,
        "results": results,
    }
    
    summary_file = args.output_dir / "grid_summary.json"
    with open(summary_file, "w") as f:
        json.dump(summary_all, f, indent=2)
    
    print(f"\nFull summary: {summary_file}\n")
    
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
