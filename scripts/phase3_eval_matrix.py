#!/usr/bin/env python3
"""Phase 3: Evaluation Matrix Runner

Run complete evaluation matrix:
- 1 config: ALOS MOD5 COMP
- 3 scenarios: S1, S2, held_out
- 3 seeds: 42001, 42002, 42003
- Total: 9 evaluations
"""

import sys
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from auv_sim2sim.stonefish_env import StonefishEnv
from auv_sim2sim.observation import ObservationBuilder
from auv_sim2sim.policy_inference import BCPPOPolicy
from auv_sim2sim.evaluator import evaluate_episode, save_summary, EpisodeResult

# Configuration
STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1_sim2sim")

# Evaluation matrix
CONFIGS = ["alos_mod5_comp"]  # Can expand to multiple checkpoints
SCENARIOS = ["S1", "S2", "held_out"]
SEEDS = [42001, 42002, 42003]


def run_matrix():
    """Run complete evaluation matrix."""
    
    print("=" * 80)
    print("Goal1 Sim2Sim Evaluation Matrix")
    print("=" * 80)
    print(f"Configs: {len(CONFIGS)}")
    print(f"Scenarios: {len(SCENARIOS)}")
    print(f"Seeds: {len(SEEDS)}")
    print(f"Total evaluations: {len(CONFIGS) * len(SCENARIOS) * len(SEEDS)}")
    print(f"Output: {OUTPUT_DIR}")
    print("=" * 80)
    
    # Load policy once
    print("\n[1/3] Loading policy...")
    policy = BCPPOPolicy(CHECKPOINT, device='cpu')
    obs_builder = ObservationBuilder(device='cpu')
    print("✓ Policy loaded")
    
    # Run matrix
    print("\n[2/3] Running evaluation matrix...")
    
    results: List[EpisodeResult] = []
    total = len(CONFIGS) * len(SCENARIOS) * len(SEEDS)
    current = 0
    failed = 0
    
    for config in CONFIGS:
        for scenario in SCENARIOS:
            for seed in SEEDS:
                current += 1
                run_id = f"{config}_{scenario}_seed{seed}"
                
                print(f"\n[{current}/{total}] {run_id}")
                
                # Output paths
                run_dir = OUTPUT_DIR / config / scenario / f"seed{seed}"
                summary_path = run_dir / "summary.json"
                trace_path = run_dir / "trace.json"
                
                try:
                    # Create environment
                    with StonefishEnv(STONEFISH_BIN, MESH_FILE, scenario=scenario) as env:
                        # Run evaluation
                        result = evaluate_episode(
                            env=env,
                            policy=policy,
                            obs_builder=obs_builder,
                            config_name=config,
                            seed=seed,
                            save_trace=True,
                            trace_path=trace_path,
                        )
                        
                        # Save result
                        save_summary(result, summary_path)
                        results.append(result)
                        
                        # Print result
                        status_icon = "✅" if result.success else "❌"
                        print(f"  {status_icon} Status: {result.status}")
                        print(f"     Distance: {result.distance_traveled:.2f}m")
                        print(f"     Speed: {result.avg_speed_mps:.2f} m/s")
                        print(f"     Duration: {result.duration_s:.2f}s")
                        
                        if not result.success:
                            failed += 1
                
                except Exception as e:
                    print(f"  ❌ FAILED: {e}")
                    failed += 1
                    
                    # Save error result
                    error_result = EpisodeResult(
                        config=config,
                        scenario=scenario,
                        seed=seed,
                        status='crashed',
                        steps=0,
                        duration_s=0.0,
                        final_x=0.0,
                        final_y=0.0,
                        final_z=0.0,
                        distance_traveled=0.0,
                        avg_speed_mps=0.0,
                        success=False,
                        timeout=False,
                        crashed=True,
                        max_x=0.0,
                        min_z=0.0,
                        max_z=0.0,
                    )
                    save_summary(error_result, summary_path)
                    results.append(error_result)
    
    # Aggregate results
    print("\n" + "=" * 80)
    print("[3/3] Aggregating results...")
    
    aggregate = aggregate_results(results)
    
    # Save aggregate
    aggregate_path = OUTPUT_DIR / "aggregate_summary.json"
    aggregate_path.parent.mkdir(parents=True, exist_ok=True)
    with open(aggregate_path, 'w') as f:
        json.dump(aggregate, f, indent=2)
    
    # Print summary
    print("\n" + "=" * 80)
    print("EVALUATION COMPLETE")
    print("=" * 80)
    print(f"Total runs: {total}")
    print(f"Successful: {total - failed}")
    print(f"Failed: {failed}")
    print(f"Success rate: {(total - failed) / total * 100:.1f}%")
    print(f"\nAggregate saved to: {aggregate_path}")
    print("=" * 80)
    
    return 0 if failed == 0 else 1


def aggregate_results(results: List[EpisodeResult]) -> Dict[str, Any]:
    """Aggregate results across all runs.
    
    Args:
        results: List of episode results
        
    Returns:
        Aggregate dictionary
    """
    total = len(results)
    successful = sum(1 for r in results if r.success)
    crashed = sum(1 for r in results if r.crashed)
    
    # By scenario
    by_scenario = {}
    for scenario in SCENARIOS:
        scenario_results = [r for r in results if r.scenario == scenario]
        by_scenario[scenario] = {
            'total': len(scenario_results),
            'successful': sum(1 for r in scenario_results if r.success),
            'crashed': sum(1 for r in scenario_results if r.crashed),
            'avg_distance': sum(r.distance_traveled for r in scenario_results) / len(scenario_results) if scenario_results else 0.0,
            'avg_speed': sum(r.avg_speed_mps for r in scenario_results) / len(scenario_results) if scenario_results else 0.0,
        }
    
    # Overall
    aggregate = {
        'timestamp': datetime.now().isoformat(),
        'matrix': {
            'configs': CONFIGS,
            'scenarios': SCENARIOS,
            'seeds': SEEDS,
        },
        'summary': {
            'total_runs': total,
            'successful': successful,
            'failed': total - successful,
            'crashed': crashed,
            'success_rate': successful / total if total > 0 else 0.0,
        },
        'by_scenario': by_scenario,
        'by_config': {
            config: {
                'total': len([r for r in results if r.config == config]),
                'successful': len([r for r in results if r.config == config and r.success]),
            }
            for config in CONFIGS
        },
    }
    
    return aggregate


if __name__ == "__main__":
    sys.exit(run_matrix())
