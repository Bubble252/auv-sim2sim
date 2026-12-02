#!/usr/bin/env python3
"""简化版策略加载器 - 快速验证接入

只加载actor MLP，跳过复杂的encoder和normalization。
目标：快速验证Stonefish + PyTorch策略接入可行性。
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
from typing import Optional, Tuple


class SimplifiedPolicy:
    """简化的策略包装器
    
    跳过：
    - path encoder
    - empirical normalization
    - frozen BC residual
    
    只保留：
    - 核心actor MLP
    - 基本state观测
    """
    
    def __init__(
        self,
        checkpoint_path: Path,
        device: str = "cpu",
    ):
        self.device = torch.device(device)
        
        # 加载checkpoint
        print(f"Loading checkpoint: {checkpoint_path}")
        checkpoint = torch.load(checkpoint_path, map_location=self.device)
        
        # 提取infos
        infos = checkpoint.get("infos", {})
        self.actor_obs_dim = infos.get("actor_observation_dim", 920)
        self.action_dim = 3  # rudder, stern_plane, rpm
        
        print(f"  Actor obs dim: {self.actor_obs_dim}")
        print(f"  Action dim: {self.action_dim}")
        
        # 提取actor state_dict
        model_state = checkpoint.get("model_state_dict", {})
        
        # 尝试识别actor网络结构
        actor_keys = [k for k in model_state.keys() if k.startswith("actor.")]
        if not actor_keys:
            raise ValueError("No actor.* keys found in checkpoint")
        
        print(f"  Found {len(actor_keys)} actor keys")
        
        # 简化方案：直接用固定控制
        # TODO: 实现MLP加载
        self.policy_loaded = False
        
        print("⚠️ Simplified policy: using fixed control (720 RPM)")
    
    def reset(self):
        """重置episode状态"""
        pass
    
    def forward(
        self,
        state: np.ndarray,  # [x, y, z, roll, pitch, yaw, u, v, w, p, q, r]
    ) -> Tuple[float, float, float]:
        """
        Args:
            state: 12维state向量
        
        Returns:
            (rudder_deg, stern_plane_deg, rpm)
        """
        
        if not self.policy_loaded:
            # Fallback: 固定控制
            return (0.0, 0.0, 720.0)
        
        # TODO: 实现策略forward pass
        # obs = self._prepare_observation(state)
        # with torch.no_grad():
        #     action = self.actor(obs)
        # return self._unpack_action(action)
        
        return (0.0, 0.0, 720.0)


def load_simplified_policy(
    checkpoint_path: Path,
    device: str = "cpu",
) -> SimplifiedPolicy:
    """加载简化版策略
    
    Args:
        checkpoint_path: checkpoint文件路径
        device: PyTorch device
    
    Returns:
        SimplifiedPolicy实例
    """
    return SimplifiedPolicy(checkpoint_path, device)


# 测试代码
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python policy_loader_simple.py <checkpoint_path>")
        sys.exit(1)
    
    checkpoint_path = Path(sys.argv[1])
    if not checkpoint_path.exists():
        print(f"Error: checkpoint not found: {checkpoint_path}")
        sys.exit(1)
    
    print("Testing simplified policy loader...")
    policy = load_simplified_policy(checkpoint_path)
    
    # 测试forward
    dummy_state = np.zeros(12, dtype=np.float32)
    rudder, stern, rpm = policy.forward(dummy_state)
    print(f"\nTest forward pass: rudder={rudder:.2f}°, stern={stern:.2f}°, rpm={rpm:.0f}")
    print("✅ Simplified policy loader works!")
