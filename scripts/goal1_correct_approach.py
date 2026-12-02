#!/usr/bin/env python3
"""Goal1 Sim2Sim: 使用evaluate_pc_ppo.py的正确评估方案"""

import subprocess
import json
from pathlib import Path

# Paths
EVAL_SCRIPT = "/data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-c380203/scripts/evaluate_pc_ppo.py"
CHECKPOINT = "/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt"
PYTHON = "/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python"
OUTPUT_DIR = Path("/data/yhx/underwater-robotics/runs/goal1_sim2sim_correct")

# 需要找到合适的env和training config
# 从goal195的例子可以看到需要这些参数：
# --training-config
# --checkpoint  
# --environment-config
# --seed-start, --seed-count
# --device, --dtype
# --curriculum-stage
# --action-mode
# --output

print("=" * 80)
print("Goal1 Sim2Sim: 正确方案 - 使用evaluate_pc_ppo.py")
print("=" * 80)

# 首先需要找到合适的config文件
print("\n需要的配置文件：")
print("1. Environment config (env_*.json)")
print("2. Training config (train_*.json)")
print()
print("参考goal195，这些config定义了：")
print("- 场景参数（路径、速度、深度等）")
print("- 策略架构（encoder、MLP结构）")
print("- Curriculum设置")
print()
print("下一步：")
print("1. 在auv-local中找到或创建S1/S2/held_out的env config")
print("2. 使用checkpoint对应的training config")
print("3. 调用evaluate_pc_ppo.py")
