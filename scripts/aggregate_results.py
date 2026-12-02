#!/usr/bin/env python3
"""评估结果汇总

从评估矩阵的所有 cells 中收集结果，生成汇总报告。
计算每个 scenario/seed 的统计量和 Stonefish vs PVS 配对比较。

使用：
    python aggregate_results.py --matrix configs/goal1_phase3_screen_matrix.json --output artifacts/screen/aggregate_summary.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
from collections import defaultdict
import numpy as np


def load_matrix_config(config_path: Path) -> Dict[str, Any]:
    """加载矩阵配置文件。"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_cell_result(cell: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """加载单个 cell 的结果。

    Args:
        cell: Cell 配置

    Returns:
        结果字典，如果不存在则返回 None
    """
    output_dir = Path(cell['output_dir'])
    summary_file = output_dir / 'summary.json'

    if not summary_file.exists():
        return None

    try:
        with open(summary_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"  ⚠ Failed to load {summary_file}: {e}")
        return None


def aggregate_results(config_path: Path, output_path: Path) -> Dict[str, Any]:
    """汇总所有评估结果。

    Args:
        config_path: 矩阵配置文件路径
        output_path: 输出汇总文件路径

    Returns:
        汇总结果字典
    """
    print("=" * 80)
    print("评估结果汇总器")
    print("=" * 80)
    print(f"Matrix config: {config_path}")
    print(f"Output: {output_path}")
    print()

    # 加载配置
    config = load_matrix_config(config_path)
    matrix_id = config['matrix_id']
    phase = config['phase']
    total_cells = config['total_cells']

    print(f"Matrix ID: {matrix_id}")
    print(f"Phase: {phase}")
    print(f"Total cells: {total_cells}")
    print()

    # 收集结果
    print("Collecting results from cells...")
    results_by_cell = {}
    missing_cells = []

    for cell in config['cells']:
        cell_id = cell['id']
        result = load_cell_result(cell)

        if result is not None:
            results_by_cell[cell_id] = {
                'cell': cell,
                'result': result,
            }
            print(f"  ✓ {cell_id}")
        else:
            missing_cells.append(cell_id)
            print(f"  ✗ {cell_id} (missing)")

    loaded_count = len(results_by_cell)
    missing_count = len(missing_cells)

    print()
    print(f"Loaded: {loaded_count}/{total_cells} cells")
    if missing_count > 0:
        print(f"Missing: {missing_count} cells")
        print(f"  {missing_cells}")

    # 按 simulator/scenario/seed 组织结果
    print()
    print("Organizing results...")

    by_simulator = defaultdict(lambda: defaultdict(list))

    for cell_id, data in results_by_cell.items():
        cell = data['cell']
        result = data['result']

        sim = cell['simulator']
        scenario = cell['scenario']
        seed = cell['seed']

        by_simulator[sim][scenario].append({
            'seed': seed,
            'result': result,
        })

    # 计算统计量
    print("Computing statistics...")

    summary = {
        'matrix_id': matrix_id,
        'phase': phase,
        'total_cells': total_cells,
        'loaded_cells': loaded_count,
        'missing_cells': missing_count,
        'missing_cell_ids': missing_cells,
        'by_simulator': {},
    }

    for sim, scenarios in by_simulator.items():
        sim_summary = {}

        for scenario, runs in scenarios.items():
            # 提取关键指标
            speeds = []
            distances = []
            completions = []
            successes = []

            for run in runs:
                result = run['result']
                # 假设 result 中有这些字段（需要根据实际格式调整）
                if 'speed_ms' in result:
                    speeds.append(result['speed_ms'])
                if 'distance_m' in result:
                    distances.append(result['distance_m'])
                if 'completion' in result:
                    completions.append(result['completion'])
                if 'success' in result:
                    successes.append(1 if result['success'] else 0)

            # 计算统计量
            scenario_stats = {
                'n_runs': len(runs),
                'seeds': sorted([r['seed'] for r in runs]),
            }

            if speeds:
                scenario_stats['speed_ms'] = {
                    'mean': float(np.mean(speeds)),
                    'std': float(np.std(speeds)),
                    'min': float(np.min(speeds)),
                    'max': float(np.max(speeds)),
                }

            if distances:
                scenario_stats['distance_m'] = {
                    'mean': float(np.mean(distances)),
                    'std': float(np.std(distances)),
                    'min': float(np.min(distances)),
                    'max': float(np.max(distances)),
                }

            if completions:
                scenario_stats['completion'] = {
                    'mean': float(np.mean(completions)),
                    'std': float(np.std(completions)),
                }

            if successes:
                scenario_stats['success_rate'] = float(np.mean(successes))

            sim_summary[scenario] = scenario_stats

        summary['by_simulator'][sim] = sim_summary

    # 计算 Stonefish vs PVS 配对比较（如果两者都有）
    if 'stonefish' in by_simulator and 'pvs' in by_simulator:
        print("Computing Stonefish vs PVS comparison...")

        comparison = {}

        for scenario in config['scenarios']:
            if scenario not in by_simulator['stonefish'] or scenario not in by_simulator['pvs']:
                continue

            sf_runs = {r['seed']: r['result'] for r in by_simulator['stonefish'][scenario]}
            pvs_runs = {r['seed']: r['result'] for r in by_simulator['pvs'][scenario]}

            # 找到配对的 seeds
            paired_seeds = sorted(set(sf_runs.keys()) & set(pvs_runs.keys()))

            if not paired_seeds:
                continue

            # 计算配对差异
            speed_diffs = []
            distance_diffs = []

            for seed in paired_seeds:
                sf = sf_runs[seed]
                pvs = pvs_runs[seed]

                if 'speed_ms' in sf and 'speed_ms' in pvs:
                    # Degradation = (Stonefish - PVS) / PVS
                    if pvs['speed_ms'] > 0:
                        degradation = (sf['speed_ms'] - pvs['speed_ms']) / pvs['speed_ms']
                        speed_diffs.append(degradation)

                if 'distance_m' in sf and 'distance_m' in pvs:
                    if pvs['distance_m'] > 0:
                        degradation = (sf['distance_m'] - pvs['distance_m']) / pvs['distance_m']
                        distance_diffs.append(degradation)

            scenario_comparison = {
                'paired_seeds': paired_seeds,
                'n_pairs': len(paired_seeds),
            }

            if speed_diffs:
                scenario_comparison['speed_degradation'] = {
                    'mean': float(np.mean(speed_diffs)),
                    'std': float(np.std(speed_diffs)),
                    'min': float(np.min(speed_diffs)),
                    'max': float(np.max(speed_diffs)),
                }

            if distance_diffs:
                scenario_comparison['distance_degradation'] = {
                    'mean': float(np.mean(distance_diffs)),
                    'std': float(np.std(distance_diffs)),
                }

            comparison[scenario] = scenario_comparison

        summary['stonefish_vs_pvs'] = comparison

    # 写入文件
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print()
    print(f"✓ Summary written to: {output_path}")

    # 打印摘要
    print()
    print("=" * 80)
    print("Summary Statistics")
    print("=" * 80)

    for sim, scenarios in summary['by_simulator'].items():
        print(f"\n{sim.upper()}:")
        for scenario, stats in scenarios.items():
            print(f"  {scenario}:")
            print(f"    Runs: {stats['n_runs']}")
            if 'speed_ms' in stats:
                print(f"    Speed: {stats['speed_ms']['mean']:.3f} ± {stats['speed_ms']['std']:.3f} m/s")
            if 'success_rate' in stats:
                print(f"    Success rate: {stats['success_rate']:.1%}")

    if 'stonefish_vs_pvs' in summary:
        print("\nSTONEFISH vs PVS:")
        for scenario, comp in summary['stonefish_vs_pvs'].items():
            print(f"  {scenario}:")
            if 'speed_degradation' in comp:
                deg = comp['speed_degradation']['mean']
                print(f"    Speed degradation: {deg:.1%}")

    return summary


def main():
    parser = argparse.ArgumentParser(description='评估结果汇总')
    parser.add_argument(
        '--matrix',
        type=str,
        required=True,
        help='矩阵配置文件路径'
    )
    parser.add_argument(
        '--output',
        type=str,
        required=True,
        help='输出汇总文件路径'
    )

    args = parser.parse_args()

    config_path = Path(args.matrix)
    output_path = Path(args.output)

    try:
        summary = aggregate_results(config_path, output_path)

        # 检查是否有缺失的 cells
        if summary['missing_cells'] > 0:
            print()
            print(f"⚠ Warning: {summary['missing_cells']} cells missing results")
            sys.exit(1)
        else:
            print()
            print("✅ All cells have results")
            sys.exit(0)

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
