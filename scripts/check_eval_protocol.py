#!/usr/bin/env python3
"""评估协议检查器

在启动评估前检查所有协议约束，失败时非零退出。
遵循 AGENTS.md §5 评估纪律和 Goal1 Phase2 硬门要求。

使用：
    python check_eval_protocol.py --matrix configs/goal1_phase3_screen_matrix.json --strict
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any, List, Tuple


# 常量定义
HELD_OUT_SEEDS = list(range(100, 150))
VALID_SCENARIOS = ['S1', 'S2', 'held_out']
VALID_SIMULATORS = ['stonefish', 'pvs']


class ProtocolError(Exception):
    """协议违规错误"""
    pass


def load_matrix_config(config_path: Path) -> Dict[str, Any]:
    """加载矩阵配置文件。

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典

    Raises:
        ProtocolError: 文件不存在或格式错误
    """
    if not config_path.exists():
        raise ProtocolError(f"Matrix config not found: {config_path}")

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        return config
    except json.JSONDecodeError as e:
        raise ProtocolError(f"Invalid JSON in config: {e}")


def check_checkpoint_exists(checkpoint_path: str, strict: bool = True) -> Tuple[bool, str]:
    """检查 checkpoint 文件是否存在。

    Args:
        checkpoint_path: Checkpoint 路径
        strict: 严格模式（文件必须存在）

    Returns:
        (通过, 消息)
    """
    path = Path(checkpoint_path)
    if path.exists():
        return True, f"✓ Checkpoint exists: {checkpoint_path}"
    else:
        msg = f"✗ Checkpoint not found: {checkpoint_path}"
        if strict:
            return False, msg
        else:
            return True, f"⚠ {msg} (non-strict mode, skipped)"


def check_seeds_non_heldout(seeds: List[int]) -> Tuple[bool, str]:
    """检查 seeds 不在 held-out 范围内。

    Args:
        seeds: Seeds 列表

    Returns:
        (通过, 消息)
    """
    heldout_seeds = [s for s in seeds if s in HELD_OUT_SEEDS]
    if heldout_seeds:
        return False, f"✗ Seeds in held-out range [100-149]: {heldout_seeds}"
    return True, f"✓ All seeds outside held-out range: {seeds}"


def check_scenarios_valid(scenarios: List[str]) -> Tuple[bool, str]:
    """检查 scenarios 有效性。

    Args:
        scenarios: Scenarios 列表

    Returns:
        (通过, 消息)
    """
    invalid = [s for s in scenarios if s not in VALID_SCENARIOS]
    if invalid:
        return False, f"✗ Invalid scenarios: {invalid}, valid: {VALID_SCENARIOS}"
    return True, f"✓ All scenarios valid: {scenarios}"


def check_simulators_valid(simulators: List[str]) -> Tuple[bool, str]:
    """检查 simulators 有效性。

    Args:
        simulators: Simulators 列表

    Returns:
        (通过, 消息)
    """
    invalid = [s for s in simulators if s not in VALID_SIMULATORS]
    if invalid:
        return False, f"✗ Invalid simulators: {invalid}, valid: {VALID_SIMULATORS}"
    return True, f"✓ All simulators valid: {simulators}"


def check_matrix_complete(config: Dict[str, Any]) -> Tuple[bool, str]:
    """检查矩阵完整性。

    Args:
        config: 配置字典

    Returns:
        (通过, 消息)
    """
    expected_cells = (
        len(config['scenarios']) *
        len(config['seeds']) *
        len(config['simulators'])
    )

    actual_cells = len(config['cells'])

    if actual_cells != expected_cells:
        return False, (
            f"✗ Matrix incomplete: expected {expected_cells} cells "
            f"({len(config['scenarios'])} scenarios × {len(config['seeds'])} seeds × "
            f"{len(config['simulators'])} simulators), got {actual_cells}"
        )

    return True, f"✓ Matrix complete: {actual_cells} cells"


def check_cells_unique(config: Dict[str, Any]) -> Tuple[bool, str]:
    """检查 cells ID 唯一性。

    Args:
        config: 配置字典

    Returns:
        (通过, 消息)
    """
    cell_ids = [cell['id'] for cell in config['cells']]
    unique_ids = set(cell_ids)

    if len(unique_ids) != len(cell_ids):
        duplicates = [cid for cid in cell_ids if cell_ids.count(cid) > 1]
        return False, f"✗ Duplicate cell IDs: {set(duplicates)}"

    return True, f"✓ All cell IDs unique: {len(cell_ids)} cells"


def check_observation_schema(config: Dict[str, Any]) -> Tuple[bool, str]:
    """检查观测 schema 配置。

    Args:
        config: 配置字典

    Returns:
        (通过, 消息)
    """
    if 'protocol' not in config:
        return False, "✗ Missing 'protocol' section in config"

    protocol = config['protocol']

    # 检查观测格式
    expected_format = '12+5+3'
    if protocol.get('observation_format') != expected_format:
        return False, (
            f"✗ Observation format mismatch: expected '{expected_format}', "
            f"got '{protocol.get('observation_format')}'"
        )

    # 检查归一化方式
    expected_norm = 'group_wise'
    if protocol.get('normalization') != expected_norm:
        return False, (
            f"✗ Normalization mismatch: expected '{expected_norm}', "
            f"got '{protocol.get('normalization')}'"
        )

    return True, (
        f"✓ Observation schema valid: {protocol['observation_format']} "
        f"({protocol['normalization']} normalization)"
    )


def check_paired_seeds(config: Dict[str, Any]) -> Tuple[bool, str]:
    """检查 Stonefish 和 PVS 使用相同 seeds。

    Args:
        config: 配置字典

    Returns:
        (通过, 消息)
    """
    simulators = config['simulators']

    if len(simulators) < 2:
        return True, "⚠ Only one simulator, seed pairing not applicable"

    # 提取每个 simulator 的 seeds
    simulator_seeds = {}
    for cell in config['cells']:
        sim = cell['simulator']
        if sim not in simulator_seeds:
            simulator_seeds[sim] = set()
        simulator_seeds[sim].add((cell['scenario'], cell['seed']))

    # 检查每对 simulator 是否有相同的 (scenario, seed) 组合
    simulators_list = list(simulator_seeds.keys())
    for i in range(len(simulators_list)):
        for j in range(i + 1, len(simulators_list)):
            sim1, sim2 = simulators_list[i], simulators_list[j]
            seeds1, seeds2 = simulator_seeds[sim1], simulator_seeds[sim2]

            if seeds1 != seeds2:
                diff1 = seeds1 - seeds2
                diff2 = seeds2 - seeds1
                return False, (
                    f"✗ Seed pairing mismatch between {sim1} and {sim2}:\n"
                    f"  {sim1} only: {diff1}\n"
                    f"  {sim2} only: {diff2}"
                )

    return True, f"✓ Seeds paired across simulators: {len(simulator_seeds[simulators_list[0]])} pairs"


def run_protocol_checks(config_path: Path, strict: bool = True) -> bool:
    """运行所有协议检查。

    Args:
        config_path: 配置文件路径
        strict: 严格模式

    Returns:
        所有检查是否通过
    """
    print("=" * 80)
    print("评估协议检查器")
    print("=" * 80)
    print(f"Config: {config_path}")
    print(f"Mode: {'strict' if strict else 'non-strict'}")
    print()

    all_passed = True
    checks = []

    try:
        # 加载配置
        config = load_matrix_config(config_path)
        print(f"✓ Config loaded: {config['matrix_id']}")
        print()

        # 运行检查
        checks = [
            ("Checkpoint exists", check_checkpoint_exists, config['checkpoint']['path'], strict),
            ("Seeds non-heldout", check_seeds_non_heldout, config['seeds']),
            ("Scenarios valid", check_scenarios_valid, config['scenarios']),
            ("Simulators valid", check_simulators_valid, config['simulators']),
            ("Matrix complete", check_matrix_complete, config),
            ("Cell IDs unique", check_cells_unique, config),
            ("Observation schema", check_observation_schema, config),
            ("Seeds paired", check_paired_seeds, config),
        ]

        print("Running checks...")
        print("-" * 80)

        for name, check_func, *args in checks:
            passed, message = check_func(*args)
            print(f"{name:30s}: {message}")

            if not passed:
                all_passed = False

        print("-" * 80)
        print()

    except ProtocolError as e:
        print(f"✗ Protocol error: {e}")
        all_passed = False

    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        all_passed = False

    # 输出结果
    if all_passed:
        print("✅ ALL CHECKS PASSED")
        print()
        print("Protocol requirements satisfied. Ready to run evaluation.")
        return True
    else:
        print("❌ CHECKS FAILED")
        print()
        print("Protocol violations detected. Cannot proceed with evaluation.")
        print("Fix the issues above and re-run this check.")
        return False


def main():
    parser = argparse.ArgumentParser(description='评估协议检查器')
    parser.add_argument(
        '--matrix',
        type=str,
        required=True,
        help='矩阵配置文件路径'
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='严格模式（checkpoint 必须存在）'
    )

    args = parser.parse_args()

    config_path = Path(args.matrix)
    passed = run_protocol_checks(config_path, strict=args.strict)

    # 非零退出如果检查失败
    sys.exit(0 if passed else 1)


if __name__ == '__main__':
    main()
