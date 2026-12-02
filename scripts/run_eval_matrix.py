#!/usr/bin/env python3
"""批量运行评估矩阵

根据矩阵配置文件批量运行评估任务。
支持串行和并行执行模式。

使用：
    # 运行 Stonefish 评估
    python run_eval_matrix.py --matrix configs/goal1_phase3_screen_matrix.json --simulator stonefish

    # 运行 PVS 评估
    python run_eval_matrix.py --matrix configs/goal1_phase3_screen_matrix.json --simulator pvs

    # Dry run（不实际执行）
    python run_eval_matrix.py --matrix configs/goal1_phase3_screen_matrix.json --dry-run
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime


def load_matrix_config(config_path: Path) -> Dict[str, Any]:
    """加载矩阵配置文件。"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def filter_cells_by_simulator(cells: List[Dict[str, Any]], simulator: str) -> List[Dict[str, Any]]:
    """筛选指定 simulator 的 cells。"""
    return [cell for cell in cells if cell['simulator'] == simulator]


def run_stonefish_eval(cell: Dict[str, Any], dry_run: bool = False) -> bool:
    """运行单个 Stonefish 评估。

    Args:
        cell: Cell 配置
        dry_run: 是否只打印命令不执行

    Returns:
        是否成功
    """
    scenario = cell['scenario']
    seed = cell['seed']
    checkpoint = cell['checkpoint']
    output_dir = Path(cell['output_dir'])

    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)

    # 构建命令
    # TODO: 这里需要实际的评估脚本路径
    # 现在使用占位符命令
    cmd = [
        'python3', 'scripts/evaluate_stonefish.py',
        '--checkpoint', checkpoint,
        '--scenario', scenario,
        '--seed', str(seed),
        '--output', str(output_dir / 'summary.json'),
        '--episodes', str(output_dir / 'episodes.jsonl'),
    ]

    print(f"  Running: {' '.join(cmd)}")

    if dry_run:
        print(f"  [DRY RUN] Would execute: {cell['id']}")
        return True

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,  # 10 分钟超时
        )

        if result.returncode == 0:
            print(f"  ✓ Success: {cell['id']}")
            return True
        else:
            print(f"  ✗ Failed: {cell['id']}")
            print(f"    stdout: {result.stdout}")
            print(f"    stderr: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        print(f"  ✗ Timeout: {cell['id']}")
        return False
    except Exception as e:
        print(f"  ✗ Error: {cell['id']}: {e}")
        return False


def run_pvs_eval(cell: Dict[str, Any], dry_run: bool = False) -> bool:
    """运行单个 PVS 评估。

    Args:
        cell: Cell 配置
        dry_run: 是否只打印命令不执行

    Returns:
        是否成功
    """
    scenario = cell['scenario']
    seed = cell['seed']
    checkpoint = cell['checkpoint']
    output_dir = Path(cell['output_dir'])

    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)

    # 构建命令
    # TODO: 这里需要实际的 PVS 评估脚本路径
    cmd = [
        'python3', 'scripts/evaluate_pvs.py',
        '--checkpoint', checkpoint,
        '--scenario', scenario,
        '--seed', str(seed),
        '--output', str(output_dir / 'summary.json'),
        '--episodes', str(output_dir / 'episodes.jsonl'),
    ]

    print(f"  Running: {' '.join(cmd)}")

    if dry_run:
        print(f"  [DRY RUN] Would execute: {cell['id']}")
        return True

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
        )

        if result.returncode == 0:
            print(f"  ✓ Success: {cell['id']}")
            return True
        else:
            print(f"  ✗ Failed: {cell['id']}")
            print(f"    stdout: {result.stdout}")
            print(f"    stderr: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        print(f"  ✗ Timeout: {cell['id']}")
        return False
    except Exception as e:
        print(f"  ✗ Error: {cell['id']}: {e}")
        return False


def run_eval_matrix(
    config_path: Path,
    simulator: str = None,
    dry_run: bool = False,
) -> bool:
    """运行评估矩阵。

    Args:
        config_path: 矩阵配置文件路径
        simulator: 指定 simulator ('stonefish', 'pvs', None=全部)
        dry_run: 是否只打印命令不执行

    Returns:
        所有任务是否成功
    """
    print("=" * 80)
    print("批量评估运行器")
    print("=" * 80)
    print(f"Config: {config_path}")
    print(f"Simulator: {simulator or 'all'}")
    print(f"Mode: {'dry-run' if dry_run else 'execute'}")
    print()

    # 加载配置
    config = load_matrix_config(config_path)
    print(f"Matrix ID: {config['matrix_id']}")
    print(f"Phase: {config['phase']}")
    print(f"Total cells: {config['total_cells']}")
    print()

    # 筛选 cells
    cells = config['cells']
    if simulator:
        cells = filter_cells_by_simulator(cells, simulator)
        print(f"Filtered to {len(cells)} cells for simulator '{simulator}'")

    if not cells:
        print("No cells to run!")
        return True

    # 运行评估
    print()
    print(f"Running {len(cells)} evaluations...")
    print("-" * 80)

    start_time = datetime.now()
    success_count = 0
    fail_count = 0

    for i, cell in enumerate(cells, 1):
        print(f"\n[{i}/{len(cells)}] {cell['id']}")

        sim = cell['simulator']
        if sim == 'stonefish':
            success = run_stonefish_eval(cell, dry_run=dry_run)
        elif sim == 'pvs':
            success = run_pvs_eval(cell, dry_run=dry_run)
        else:
            print(f"  ✗ Unknown simulator: {sim}")
            success = False

        if success:
            success_count += 1
        else:
            fail_count += 1

    # 汇总结果
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()

    print()
    print("-" * 80)
    print(f"Completed {len(cells)} evaluations in {duration:.1f}s")
    print(f"  Success: {success_count}/{len(cells)}")
    print(f"  Failed:  {fail_count}/{len(cells)}")

    if fail_count == 0:
        print()
        print("✅ ALL EVALUATIONS PASSED")
        return True
    else:
        print()
        print(f"❌ {fail_count} EVALUATIONS FAILED")
        return False


def main():
    parser = argparse.ArgumentParser(description='批量运行评估矩阵')
    parser.add_argument(
        '--matrix',
        type=str,
        required=True,
        help='矩阵配置文件路径'
    )
    parser.add_argument(
        '--simulator',
        type=str,
        choices=['stonefish', 'pvs'],
        help='指定 simulator（默认运行全部）'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='只打印命令，不实际执行'
    )

    args = parser.parse_args()

    config_path = Path(args.matrix)
    success = run_eval_matrix(
        config_path=config_path,
        simulator=args.simulator,
        dry_run=args.dry_run,
    )

    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
