#!/usr/bin/env python3
"""生成 Sim2Sim 评估矩阵配置文件

根据 checkpoint、scenarios、seeds 生成完整的评估矩阵。
遵循 settled_局部规划器_反应式 的矩阵格式标准。

使用：
    python generate_eval_matrix.py --phase screen --output configs/goal1_phase3_screen_matrix.json
    python generate_eval_matrix.py --phase formal --output configs/goal1_phase4_formal_matrix.json
"""

import argparse
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime


# 常量定义（遵循 CODE_INTERFACE_CONTRACT.md）
CHECKPOINT_PATH = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"

# Gate 阈值常量（来自 Goal1 Phase2 文档 D3/D9 决议）
GATE_SAFETY_MAX = 0.02              # 安全终止容忍率（2%）
GATE_COMPLETION_MIN = 0.70          # 最小路径完成度（70%）
GATE_SPEED_MIN_MS = 1.0             # 最小平均速度（m/s）
GATE_PVS_DEGRADATION_MAX = 0.30     # PVS 退化容忍率（30%）

SCENARIOS = {
    'S1': {
        'name': 'S1_simple_linear',
        'duration_s': 60.0,
        'description': 'Simple straight-line path',
    },
    'S2': {
        'name': 'S2_medium',
        'duration_s': 90.0,
        'description': 'Medium complexity path',
    },
    'held_out': {
        'name': 'HELDOUT',
        'duration_s': 60.0,
        'description': 'Held-out scenario',
    },
}

# Seeds 定义（预注册，不可更改）
DEV_SEEDS = [20, 21, 22, 23, 24]  # Development seeds
SCREEN_SEEDS = DEV_SEEDS[:3]      # Screen 用前 3 个
FORMAL_SEEDS = DEV_SEEDS          # Formal 用全部 5 个

HELD_OUT_SEEDS = list(range(100, 150))  # 100-149 全程关闭


def compute_checkpoint_hash(checkpoint_path: str) -> str:
    """计算 checkpoint 文件的 SHA256 哈希值。

    Args:
        checkpoint_path: Checkpoint 文件路径

    Returns:
        SHA256 哈希字符串（前 16 位）
    """
    path = Path(checkpoint_path)
    if not path.exists():
        # 如果文件不存在，返回占位符（实际使用时会在服务器上计算）
        return "PENDING_HASH"

    sha256 = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            sha256.update(chunk)
    return sha256.hexdigest()[:16]


def generate_matrix_config(
    phase: str,
    checkpoint_path: str,
    output_path: Path,
    include_pvs_baseline: bool = True,
) -> Dict[str, Any]:
    """生成评估矩阵配置文件。

    Args:
        phase: 'screen' 或 'formal'
        checkpoint_path: Checkpoint 路径
        output_path: 输出配置文件路径
        include_pvs_baseline: 是否包含 PVS 基线

    Returns:
        配置字典
    """
    # 根据 phase 选择 scenarios 和 seeds
    if phase == 'screen':
        scenarios = ['S1', 'S2']  # Screen 不包含 held_out
        seeds = SCREEN_SEEDS
    elif phase == 'formal':
        scenarios = ['S1', 'S2', 'held_out']
        seeds = FORMAL_SEEDS
    else:
        raise ValueError(f"Unknown phase: {phase}. Must be 'screen' or 'formal'")

    # 验证 seeds 不在 held-out 范围内
    for seed in seeds:
        if seed in HELD_OUT_SEEDS:
            raise ValueError(f"Seed {seed} is in held-out range [100-149], forbidden!")

    # 生成矩阵 ID
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    matrix_id = f"goal1_phase_{phase}_{timestamp}"

    # 计算 checkpoint hash
    checkpoint_hash = compute_checkpoint_hash(checkpoint_path)

    # 生成 cells
    cells = []
    simulators = ['stonefish']
    if include_pvs_baseline:
        simulators.append('pvs')

    for simulator in simulators:
        for scenario in scenarios:
            for seed in seeds:
                cell_id = f"{simulator}_{scenario}_seed{seed}"
                cell = {
                    'id': cell_id,
                    'simulator': simulator,
                    'scenario': scenario,
                    'scenario_config': SCENARIOS[scenario],
                    'seed': seed,
                    'checkpoint': checkpoint_path,
                    'checkpoint_hash': checkpoint_hash,
                    'output_dir': f"artifacts/{phase}/{simulator}/{scenario}/seed{seed}",
                }
                cells.append(cell)

    total_cells = len(cells)

    # 构建配置
    config = {
        'matrix_id': matrix_id,
        'phase': phase,
        'created': datetime.now().isoformat(),
        'checkpoint': {
            'path': checkpoint_path,
            'hash': checkpoint_hash,
        },
        'scenarios': scenarios,
        'seeds': seeds,
        'simulators': simulators,
        'total_cells': total_cells,
        'cells': cells,
        'protocol': {
            'observation_format': '12+5+3',
            'normalization': 'group_wise',
            'path_features': ['cross_track', 'vertical_error', 'heading_error', 'pitch_error', 'lookahead'],
            'held_out_seeds': HELD_OUT_SEEDS,
        },
        'gate': {
            'hard': {
                'no_nan_inf': True,
                'no_crashes': True,
                'checkpoint_hash_match': True,
                'seeds_paired': True,
                'matrix_complete': True,
            },
            'soft': {
                'speed_min_ms': GATE_SPEED_MIN_MS,
                'pvs_degradation_max': GATE_PVS_DEGRADATION_MAX,
                'completion_min': GATE_COMPLETION_MIN,
                'safety_max': GATE_SAFETY_MAX,
            }
        }
    }

    # 写入文件
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    return config


def main():
    parser = argparse.ArgumentParser(description='生成 Sim2Sim 评估矩阵配置')
    parser.add_argument(
        '--phase',
        type=str,
        required=True,
        choices=['screen', 'formal'],
        help='评估阶段: screen (3 seeds, S1+S2) 或 formal (5 seeds, S1+S2+held_out)'
    )
    parser.add_argument(
        '--checkpoint',
        type=str,
        default=CHECKPOINT_PATH,
        help=f'Checkpoint 路径 (默认: {CHECKPOINT_PATH})'
    )
    parser.add_argument(
        '--output',
        type=str,
        required=True,
        help='输出配置文件路径 (例: configs/goal1_phase3_screen_matrix.json)'
    )
    parser.add_argument(
        '--no-pvs-baseline',
        action='store_true',
        help='不生成 PVS 基线 cells（仅用于快速测试）'
    )

    args = parser.parse_args()

    print(f"生成 {args.phase} 阶段评估矩阵配置...")
    print(f"Checkpoint: {args.checkpoint}")
    print(f"输出: {args.output}")

    config = generate_matrix_config(
        phase=args.phase,
        checkpoint_path=args.checkpoint,
        output_path=Path(args.output),
        include_pvs_baseline=not args.no_pvs_baseline,
    )

    print(f"\n✓ 配置生成完成:")
    print(f"  Matrix ID: {config['matrix_id']}")
    print(f"  Scenarios: {config['scenarios']}")
    print(f"  Seeds: {config['seeds']}")
    print(f"  Simulators: {config['simulators']}")
    print(f"  Total cells: {config['total_cells']}")
    print(f"\n配置已写入: {args.output}")


if __name__ == '__main__':
    main()
