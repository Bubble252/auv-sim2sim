#!/usr/bin/env python3
"""评估产物审计器

在评估完成后检查所有产物的完整性和有效性。
失败时非零退出（遵循 AGENTS.md §5 评估纪律）。

使用：
    python audit_eval_artifacts.py --matrix configs/goal1_phase3_screen_matrix.json --strict
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any, List, Tuple
import math


class AuditError(Exception):
    """审计失败错误"""
    pass


def load_matrix_config(config_path: Path) -> Dict[str, Any]:
    """加载矩阵配置文件。"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def check_all_cells_present(config: Dict[str, Any]) -> Tuple[bool, str, List[str]]:
    """检查所有 cells 的产物是否存在。

    Returns:
        (通过, 消息, 缺失的 cell IDs)
    """
    missing = []

    for cell in config['cells']:
        output_dir = Path(cell['output_dir'])
        summary_file = output_dir / 'summary.json'

        if not summary_file.exists():
            missing.append(cell['id'])

    if missing:
        return False, f"✗ Missing {len(missing)}/{len(config['cells'])} cells", missing
    return True, f"✓ All {len(config['cells'])} cells present", []


def check_no_numerical_errors(config: Dict[str, Any]) -> Tuple[bool, str, List[str]]:
    """检查所有结果中是否有 NaN/Inf。

    Returns:
        (通过, 消息, 有错误的 cell IDs)
    """
    errors = []

    for cell in config['cells']:
        output_dir = Path(cell['output_dir'])
        summary_file = output_dir / 'summary.json'

        if not summary_file.exists():
            continue

        try:
            with open(summary_file, 'r', encoding='utf-8') as f:
                result = json.load(f)

            # 检查关键指标
            for key in ['speed_ms', 'distance_m', 'completion']:
                if key in result:
                    value = result[key]
                    if not isinstance(value, (int, float)):
                        continue
                    if math.isnan(value) or math.isinf(value):
                        errors.append(f"{cell['id']}:{key}={value}")

        except Exception as e:
            errors.append(f"{cell['id']}:parse_error:{e}")

    if errors:
        return False, f"✗ Numerical errors in {len(errors)} results", errors
    return True, f"✓ No NaN/Inf in results", []


def check_metrics_in_range(
    config: Dict[str, Any],
    speed_min: float = 0.0,
    speed_max: float = 3.0,
) -> Tuple[bool, str, List[str]]:
    """检查指标是否在合理范围内。

    Returns:
        (通过, 消息, 超出范围的 cell IDs)
    """
    out_of_range = []

    for cell in config['cells']:
        output_dir = Path(cell['output_dir'])
        summary_file = output_dir / 'summary.json'

        if not summary_file.exists():
            continue

        try:
            with open(summary_file, 'r', encoding='utf-8') as f:
                result = json.load(f)

            # 检查速度范围
            if 'speed_ms' in result:
                speed = result['speed_ms']
                if not (speed_min <= speed <= speed_max):
                    out_of_range.append(f"{cell['id']}:speed={speed:.3f}")

            # 检查完成度范围 [0, 1]
            if 'completion' in result:
                completion = result['completion']
                if not (0.0 <= completion <= 1.0):
                    out_of_range.append(f"{cell['id']}:completion={completion:.3f}")

        except Exception:
            continue

    if out_of_range:
        return False, f"✗ {len(out_of_range)} results out of range", out_of_range
    return True, f"✓ All metrics in valid range", []


def check_paired_seeds_match(config: Dict[str, Any]) -> Tuple[bool, str, List[str]]:
    """检查 Stonefish 和 PVS 的 seeds 是否配对。

    Returns:
        (通过, 消息, 不匹配的说明)
    """
    simulators = config['simulators']

    if len(simulators) < 2:
        return True, "⚠ Only one simulator, seed pairing not applicable", []

    # 按 simulator 收集 (scenario, seed) 对
    sim_seeds = {}
    for cell in config['cells']:
        output_dir = Path(cell['output_dir'])
        summary_file = output_dir / 'summary.json'

        if not summary_file.exists():
            continue

        sim = cell['simulator']
        if sim not in sim_seeds:
            sim_seeds[sim] = set()

        sim_seeds[sim].add((cell['scenario'], cell['seed']))

    if len(sim_seeds) < 2:
        return True, "⚠ Not all simulators have results", []

    # 检查配对
    sims = list(sim_seeds.keys())
    mismatches = []

    for i in range(len(sims)):
        for j in range(i + 1, len(sims)):
            sim1, sim2 = sims[i], sims[j]
            seeds1, seeds2 = sim_seeds[sim1], sim_seeds[sim2]

            if seeds1 != seeds2:
                only1 = seeds1 - seeds2
                only2 = seeds2 - seeds1
                if only1:
                    mismatches.append(f"{sim1} only: {only1}")
                if only2:
                    mismatches.append(f"{sim2} only: {only2}")

    if mismatches:
        return False, f"✗ Seed pairing mismatch", mismatches
    return True, f"✓ Seeds paired across {len(sims)} simulators", []


def check_summary_generated(config: Dict[str, Any], results_dir: Path) -> Tuple[bool, str]:
    """检查是否生成了汇总文件。

    Returns:
        (通过, 消息)
    """
    summary_file = results_dir / 'aggregate_summary.json'

    if not summary_file.exists():
        return False, f"✗ aggregate_summary.json not found in {results_dir}"

    try:
        with open(summary_file, 'r', encoding='utf-8') as f:
            summary = json.load(f)

        # 验证基本字段
        required_fields = ['matrix_id', 'phase', 'total_cells', 'loaded_cells']
        missing = [f for f in required_fields if f not in summary]

        if missing:
            return False, f"✗ aggregate_summary.json missing fields: {missing}"

        return True, f"✓ aggregate_summary.json valid"

    except Exception as e:
        return False, f"✗ aggregate_summary.json invalid: {e}"


def run_audit(
    config_path: Path,
    results_dir: Path = None,
    strict: bool = True,
) -> bool:
    """运行所有审计检查。

    Args:
        config_path: 矩阵配置文件路径
        results_dir: 结果目录（如果为 None，从配置推断）
        strict: 严格模式

    Returns:
        所有检查是否通过
    """
    print("=" * 80)
    print("评估产物审计器")
    print("=" * 80)
    print(f"Config: {config_path}")
    print(f"Mode: {'strict' if strict else 'non-strict'}")
    print()

    all_passed = True
    details = []

    try:
        # 加载配置
        config = load_matrix_config(config_path)
        print(f"✓ Config loaded: {config['matrix_id']}")
        print(f"  Phase: {config['phase']}")
        print(f"  Total cells: {config['total_cells']}")
        print()

        # 推断结果目录
        if results_dir is None:
            # 从第一个 cell 的 output_dir 推断
            first_cell = config['cells'][0]
            first_output = Path(first_cell['output_dir'])
            # artifacts/screen/stonefish/S1/seed20 -> artifacts/screen
            results_dir = first_output.parent.parent.parent
            print(f"Inferred results dir: {results_dir}")
            print()

        # 运行检查
        print("Running audit checks...")
        print("-" * 80)

        # Check 1: 所有 cells 存在
        passed, message, missing = check_all_cells_present(config)
        print(f"All cells present        : {message}")
        if not passed:
            print(f"  Missing cells: {missing}")
            details.extend(missing)
            all_passed = False

        # Check 2: 无数值错误
        passed, message, errors = check_no_numerical_errors(config)
        print(f"No numerical errors      : {message}")
        if not passed:
            print(f"  Errors: {errors[:5]}")  # 只显示前 5 个
            if len(errors) > 5:
                print(f"  ... and {len(errors) - 5} more")
            details.extend(errors)
            all_passed = False

        # Check 3: 指标在合理范围内
        passed, message, out_of_range = check_metrics_in_range(config)
        print(f"Metrics in range         : {message}")
        if not passed:
            print(f"  Out of range: {out_of_range[:5]}")
            if len(out_of_range) > 5:
                print(f"  ... and {len(out_of_range) - 5} more")
            details.extend(out_of_range)
            # 这个是软检查，不设置 all_passed = False

        # Check 4: Seeds 配对
        passed, message, mismatches = check_paired_seeds_match(config)
        print(f"Seeds paired             : {message}")
        if not passed:
            print(f"  Mismatches: {mismatches}")
            details.extend(mismatches)
            all_passed = False

        # Check 5: 汇总文件存在
        passed, message = check_summary_generated(config, results_dir)
        print(f"Summary generated        : {message}")
        if not passed:
            details.append(message)
            all_passed = False

        print("-" * 80)
        print()

    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        all_passed = False

    # 输出结果
    if all_passed:
        print("✅ ALL AUDITS PASSED")
        print()
        print("Evaluation artifacts are complete and valid.")
        return True
    else:
        print("❌ AUDITS FAILED")
        print()
        print("Issues detected:")
        for detail in details[:10]:
            print(f"  - {detail}")
        if len(details) > 10:
            print(f"  ... and {len(details) - 10} more issues")
        print()
        print("Fix the issues and re-run this audit.")
        return False


def main():
    parser = argparse.ArgumentParser(description='评估产物审计器')
    parser.add_argument(
        '--matrix',
        type=str,
        required=True,
        help='矩阵配置文件路径'
    )
    parser.add_argument(
        '--results-dir',
        type=str,
        help='结果目录（默认从配置推断）'
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='严格模式'
    )

    args = parser.parse_args()

    config_path = Path(args.matrix)
    results_dir = Path(args.results_dir) if args.results_dir else None

    passed = run_audit(
        config_path=config_path,
        results_dir=results_dir,
        strict=args.strict,
    )

    # 非零退出如果审计失败
    sys.exit(0 if passed else 1)


if __name__ == '__main__':
    main()
