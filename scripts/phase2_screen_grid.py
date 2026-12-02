#!/usr/bin/env python3
"""Phase 2 Screen Grid: 5配置 × 3场景 × 3seeds评估

运行Phase 2 Screen评估（方向验证）：
- Configurations: ALOS MOD2/4/5(COMP+NOCOMP) + PE2E MOD4
- Scenarios: S1 (60s) + S2 (90s) + Held-out (60s)
- Seeds: 3个 (42001, 42002, 42003)
- 总计: 5 × 3 × 3 = 45 runs

策略checkpoints:
- ALOS MOD2: /data/yhx/underwater-robotics/checkpoints/goal1/alos_mod2_final.pt
- ALOS MOD4: /data/yhx/underwater-robotics/checkpoints/goal1/alos_mod4_final.pt
- ALOS MOD5 COMP: /data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt
- ALOS MOD5 NOCOMP: /data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_nocomp_final.pt
- PE2E MOD4: /data/yhx/underwater-robotics/checkpoints/goal1/pe2e_mod4_final.pt

用法:
  PYTHON=/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python
  $PYTHON scripts/phase2_screen_grid.py --config alos_mod5_comp --scenario S1 --seed 42001
  $PYTHON scripts/phase2_screen_grid.py --all  # 运行全部45 runs
"""

import subprocess
import sys
import os
from pathlib import Path
import json
import math
import argparse
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
import time

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
RUNS_DIR = Path("/data/yhx/underwater-robotics/runs/goal1")
CHECKPOINT_DIR = Path("/data/yhx/underwater-robotics/checkpoints/goal1")

# 场景定义（从Phase 1继承）
@dataclass
class Scenario:
    name: str
    init_x: float
    init_y: float
    init_z: float
    init_yaw: float
    duration_s: float
    num_steps: int
    control_strategy: str
    description: str

SCENARIOS = {
    "S1": Scenario(
        name="S1_simple",
        init_x=0.0, init_y=0.0, init_z=-2.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        control_strategy="policy",
        description="Simple forward motion, 60s"
    ),
    "S2": Scenario(
        name="S2_moderate",
        init_x=0.0, init_y=0.0, init_z=-3.0, init_yaw=0.0,
        duration_s=90.0, num_steps=4500,
        control_strategy="policy",
        description="Deeper water, longer duration 90s"
    ),
    "held_out": Scenario(
        name="held_out_shallow",
        init_x=0.0, init_y=0.0, init_z=-1.0, init_yaw=0.0,
        duration_s=60.0, num_steps=3000,
        control_strategy="policy",
        description="Shallow water hold-out test, 60s"
    ),
}

SEEDS = [42001, 42002, 42003]

# 策略配置
@dataclass
class Config:
    name: str
    checkpoint_path: Path
    description: str

CONFIGS = {
    "alos_mod2": Config(
        name="alos_mod2",
        checkpoint_path=CHECKPOINT_DIR / "alos_mod2_final.pt",
        description="ALOS MOD2"
    ),
    "alos_mod4": Config(
        name="alos_mod4",
        checkpoint_path=CHECKPOINT_DIR / "alos_mod4_final.pt",
        description="ALOS MOD4"
    ),
    "alos_mod5_comp": Config(
        name="alos_mod5_comp",
        checkpoint_path=CHECKPOINT_DIR / "alos_mod5_comp_final.pt",
        description="ALOS MOD5 COMP"
    ),
    "alos_mod5_nocomp": Config(
        name="alos_mod5_nocomp",
        checkpoint_path=CHECKPOINT_DIR / "alos_mod5_nocomp_final.pt",
        description="ALOS MOD5 NOCOMP"
    ),
    "pe2e_mod4": Config(
        name="pe2e_mod4",
        checkpoint_path=CHECKPOINT_DIR / "pe2e_mod4_final.pt",
        description="PE2E MOD4"
    ),
}


def load_policy_checkpoint(config: Config, seed: int):
    """加载策略checkpoint - TODO: 实现策略加载逻辑
    
    需要：
    1. 确定策略架构（PPO? SAC?）
    2. 从checkpoint加载state_dict
    3. 创建policy wrapper用于Stonefish评估
    
    参考：auv-local的训练代码
    """
    
    if not config.checkpoint_path.exists():
        print(f"⚠️ Checkpoint not found: {config.checkpoint_path}")
        print(f"  Falling back to fixed control (720 RPM)")
        return None
    
    try:
        import torch
        print(f"[Policy] Loading {config.name} from {config.checkpoint_path}")
        
        # 加载checkpoint
        checkpoint_data = torch.load(config.checkpoint_path, map_location="cpu")
        print(f"  Checkpoint keys: {list(checkpoint_data.keys())}")
        
        # TODO: 实现策略加载
        # policy = create_policy_from_checkpoint(checkpoint_data, config.name)
        # return policy
        
        print(f"  ⚠️ Policy loading not yet implemented - using fixed control")
        return None
        
    except Exception as e:
        print(f"  ❌ Failed to load checkpoint: {e}")
        print(f"  Falling back to fixed control")
        return None


def get_control_input(step: int, scenario: Scenario, policy=None, state=None, seed: int = 42001):
    """生成控制输入
    
    Args:
        step: 当前步数
        scenario: 场景定义
        policy: 加载的策略（如果为None，使用固定控制）
        state: 当前状态观测
        seed: 随机seed
    
    Returns:
        (rudder_deg, stern_plane_deg, rpm) tuple
    """
    
    if policy is None or state is None:
        # 固定控制：直线前进720 RPM
        return (0.0, 0.0, 720.0)
    
    # TODO: 策略forward pass
    # obs = prepare_observation(state)
    # with torch.no_grad():
    #     action = policy(obs)
    # rudder, stern_plane, rpm = unpack_action(action)
    # return (rudder, stern_plane, rpm)
    
    return (0.0, 0.0, 720.0)


def run_stonefish_episode(config: Config, scenario: Scenario, seed: int, output_dir: Path) -> Dict[str, Any]:
    """运行一个Stonefish episode with策略"""
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    result = {
        "status": "FAIL",
        "config": config.name,
        "scenario": scenario.name,
        "seed": seed,
        "duration_target_s": scenario.duration_s,
    }
    
    print(f"\n{'='*70}")
    print(f"Running {config.description} + {scenario.name} (seed={seed})")
    print(f"{'='*70}")
    
    try:
        # 加载策略
        policy = load_policy_checkpoint(config, seed)
        control_strategy = "policy" if policy else "fixed_720rpm"
        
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
        
        # 跳过INFO日志
        for _ in range(100):
            line = process.stdout.readline()
            if line.startswith("TRACE"):
                print(f"✅ Initial state received: t=0s")
                break
        
        # 运行episode
        print(f"[3/4] Running {scenario.num_steps} steps ({scenario.duration_s}s)...")
        traces = []
        
        for step in range(scenario.num_steps):
            # 获取控制输入
            rudder, stern, rpm = get_control_input(step, scenario, policy, None, seed)
            
            # 发送控制
            process.stdin.write(f"{rudder} {stern} {rpm}\n")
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
        
        if len(traces) >= scenario.num_steps * 0.9:
            print(f"✅ Collected {len(traces)} traces")
            
            final_t = traces[-1]["t"]
            final_x = traces[-1]["x"]
            final_y = traces[-1]["y"]
            final_z = traces[-1]["z"]
            
            # Gate检查
            has_nan = any(
                math.isnan(t.get(k, 0)) or math.isinf(t.get(k, 0))
                for t in traces for k in ["x", "y", "z", "vx", "vy", "vz"]
            )
            
            # Completion计算
            distance_traveled = math.sqrt(
                (final_x - scenario.init_x)**2 + 
                (final_y - scenario.init_y)**2
            )
            completion = min(distance_traveled / (scenario.duration_s * 1.5), 1.0)
            
            print(f"✅ Distance: {distance_traveled:.1f}m, Completion: {completion:.1%}")
            print(f"✅ Control: {control_strategy}")
            
            gate_pass = (not has_nan) and (completion > 0.3)
            
            result["status"] = "PASS" if gate_pass else "DIAGNOSTIC"
            result["steps_completed"] = len(traces)
            result["distance_traveled_m"] = distance_traveled
            result["completion"] = completion
            result["has_nan"] = has_nan
            result["gate_pass"] = gate_pass
            result["control_strategy"] = control_strategy
            
            # 保存traces
            traces_file = output_dir / f"{config.name}_{scenario.name}_seed{seed}_traces.jsonl"
            with open(traces_file, "w") as f:
                for trace in traces:
                    f.write(json.dumps(trace) + "\n")
            
            # 保存summary
            summary = {
                "config": config.name,
                "scenario": scenario.name,
                "seed": seed,
                "control_strategy": control_strategy,
                "duration_target_s": scenario.duration_s,
                "duration_actual_s": final_t,
                "steps_completed": len(traces),
                "distance_traveled_m": distance_traveled,
                "completion": completion,
                "has_nan": has_nan,
                "gate_pass": gate_pass,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            
            summary_file = output_dir / f"{config.name}_{scenario.name}_seed{seed}_summary.json"
            with open(summary_file, "w") as f:
                json.dump(summary, f, indent=2)
            
            print(f"✅ Results saved to {output_dir}/")
        
    except Exception as e:
        print(f"❌ Episode failed: {e}")
        result["error"] = str(e)
        import traceback
        result["traceback"] = traceback.format_exc()
        if 'process' in locals():
            try:
                process.kill()
            except:
                pass
    
    finally:
        result_file = output_dir / f"{config.name}_{scenario.name}_seed{seed}_result.json"
        with open(result_file, "w") as f:
            json.dump(result, f, indent=2)
    
    return result


def main():
    parser = argparse.ArgumentParser(description="Phase 2 Screen Grid")
    parser.add_argument("--config", choices=list(CONFIGS.keys()), default=None)
    parser.add_argument("--scenario", choices=list(SCENARIOS.keys()), default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--all", action="store_true", help="Run all 45 combinations")
    parser.add_argument("--output-dir", type=Path, default=RUNS_DIR / "phase2_screen")
    args = parser.parse_args()
    
    args.output_dir.mkdir(parents=True, exist_ok=True)
    
    # 决定运行哪些组合
    if args.all:
        combinations = [
            (config_name, scenario_name, seed)
            for config_name in CONFIGS.keys()
            for scenario_name in SCENARIOS.keys()
            for seed in SEEDS
        ]
    elif args.config and args.scenario and args.seed:
        combinations = [(args.config, args.scenario, args.seed)]
    elif args.config and args.scenario:
        combinations = [(args.config, args.scenario, seed) for seed in SEEDS]
    else:
        print("Error: specify --config, --scenario, --seed or use --all")
        sys.exit(1)
    
    print(f"\n{'='*70}")
    print(f"Phase 2 Screen Grid Evaluation")
    print(f"{'='*70}")
    print(f"Running {len(combinations)} combinations:")
    print(f"  Configs: {len(set(c[0] for c in combinations))}")
    print(f"  Scenarios: {len(set(c[1] for c in combinations))}")
    print(f"  Seeds: {len(set(c[2] for c in combinations))}")
    print(f"Output: {args.output_dir}")
    print(f"{'='*70}\n")
    
    # 运行
    results = []
    for i, (config_name, scenario_name, seed) in enumerate(combinations):
        print(f"\n[{i+1}/{len(combinations)}]", end=" ")
        
        config = CONFIGS[config_name]
        scenario = SCENARIOS[scenario_name]
        output_subdir = args.output_dir / config_name / scenario_name / f"seed{seed}"
        
        result = run_stonefish_episode(config, scenario, seed, output_subdir)
        results.append(result)
        
        time.sleep(0.5)
    
    # 汇总
    print(f"\n\n{'='*70}")
    print("Phase 2 Screen Summary")
    print(f"{'='*70}")
    
    passed = sum(1 for r in results if r.get("gate_pass"))
    total = len(results)
    
    print(f"Gate Results: {passed}/{total} PASS")
    
    # 按config汇总
    for config_name in CONFIGS.keys():
        config_results = [r for r in results if r["config"] == config_name]
        config_passed = sum(1 for r in config_results if r.get("gate_pass"))
        print(f"  {config_name}: {config_passed}/{len(config_results)}")
    
    # 保存汇总
    summary_all = {
        "phase": "Phase 2 Screen Grid",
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
