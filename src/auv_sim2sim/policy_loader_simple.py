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
        
        # 重建actor MLP
        self.actor = self._build_actor_mlp(model_state)
        self.action_scale = infos.get("pc", {}).get("action_full_scale", [0.349, 0.349, 1525.0])
        
        print(f"  Action scale: {self.action_scale}")
        print("✅ Actor MLP loaded successfully")
        
        self.policy_loaded = True
    
    def reset(self):
        """重置episode状态"""
        pass
    
    def _build_actor_mlp(self, model_state: dict) -> nn.Module:
        """重建actor MLP
        
        从checkpoint重建网络结构：
        131 → 512 → 256 → 128 → 3
        """
        
        # 提取actor层参数
        actor_keys = sorted([k for k in model_state.keys() if k.startswith("actor.")])
        
        # 识别层结构
        layers = []
        layer_indices = sorted(set(int(k.split(".")[1]) for k in actor_keys if k.split(".")[1].isdigit()))
        
        print(f"  Building actor MLP with {len(layer_indices)} layers...")
        
        for i, idx in enumerate(layer_indices):
            weight_key = f"actor.{idx}.weight"
            bias_key = f"actor.{idx}.bias"
            
            if weight_key not in model_state or bias_key not in model_state:
                raise ValueError(f"Missing actor layer {idx}")
            
            weight = model_state[weight_key]
            bias = model_state[bias_key]
            
            out_dim, in_dim = weight.shape
            linear = nn.Linear(in_dim, out_dim)
            linear.weight.data = weight
            linear.bias.data = bias
            
            layers.append(linear)
            
            # 除了最后一层，都加ELU激活
            if i < len(layer_indices) - 1:
                layers.append(nn.ELU())
            
            print(f"    Layer {idx}: {in_dim} → {out_dim}")
        
        actor = nn.Sequential(*layers)
        actor.eval()
        actor.to(self.device)
        
        return actor
    
    def _prepare_observation(self, state: np.ndarray) -> torch.Tensor:
        """准备观测向量
        
        简化版：用12维state填充到131维
        
        Args:
            state: [x, y, z, roll, pitch, yaw, u, v, w, p, q, r]
        
        Returns:
            131维观测tensor
        """
        
        if state.shape[0] != 12:
            raise ValueError(f"Expected 12-dim state, got {state.shape[0]}")
        
        # 简化方案：前12维是state，其余填零
        obs = np.zeros(131, dtype=np.float32)
        obs[:12] = state
        
        # 转为tensor
        obs_tensor = torch.from_numpy(obs).unsqueeze(0).to(self.device)
        
        return obs_tensor
    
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
        
        # 准备观测
        obs = self._prepare_observation(state)
        
        # Actor forward pass
        with torch.no_grad():
            action = self.actor(obs)  # [1, 3]
        
        # 转为numpy
        action_np = action.squeeze(0).cpu().numpy()  # [3]
        
        # 缩放到实际控制范围
        # action_full_scale: [rudder_rad, stern_rad, rpm]
        rudder_rad = float(action_np[0] * self.action_scale[0])
        stern_rad = float(action_np[1] * self.action_scale[1])
        rpm = float(action_np[2] * self.action_scale[2])
        
        # 转换为度数
        rudder_deg = np.degrees(rudder_rad)
        stern_deg = np.degrees(stern_rad)
        
        return (rudder_deg, stern_deg, rpm)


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
