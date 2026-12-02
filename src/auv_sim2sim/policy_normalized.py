#!/usr/bin/env python3
"""完整版策略加载器 - 包含empirical normalization

关键改进：
1. 加载checkpoint的normalization参数（mean/std）
2. 应用归一化：(obs - mean) / (std + eps)
3. 支持20维真实观测（state 12 + path 5 + command 3）
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
from typing import Tuple


class NormalizedPolicy:
    """带empirical normalization的完整策略"""
    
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
        self.action_dim = 3
        
        # 提取actor state_dict
        model_state = checkpoint.get("model_state_dict", {})
        
        # 重建actor MLP
        self.actor = self._build_actor_mlp(model_state)
        self.action_scale = infos["auv_batch_checkpoint"]["action_full_scale"]
        
        # 加载normalization参数
        norm_state = infos["normalization_state"]["actor"]
        self.norm_mean = norm_state["mean"].to(self.device)  # [1, 20]
        self.norm_std = norm_state["std"].to(self.device)    # [1, 20]
        self.norm_eps = norm_state["eps"]
        
        print(f"  Normalization: mean shape={self.norm_mean.shape}, eps={self.norm_eps}")
        print(f"  Action scale: {self.action_scale}")
        print("✅ Policy with normalization loaded successfully")
        
        self.policy_loaded = True
    
    def _build_actor_mlp(self, model_state: dict) -> nn.Module:
        """重建actor MLP"""
        
        layers = []
        layer_indices = sorted(set(int(k.split(".")[1]) for k in model_state.keys() 
                                   if k.startswith("actor.") and k.split(".")[1].isdigit()))
        
        print(f"  Building actor MLP with {len(layer_indices)} layers...")
        
        for i, idx in enumerate(layer_indices):
            weight = model_state[f"actor.{idx}.weight"]
            bias = model_state[f"actor.{idx}.bias"]
            
            out_dim, in_dim = weight.shape
            linear = nn.Linear(in_dim, out_dim)
            linear.weight.data = weight
            linear.bias.data = bias
            
            layers.append(linear)
            
            if i < len(layer_indices) - 1:
                layers.append(nn.ELU())
            
            print(f"    Layer {idx}: {in_dim} → {out_dim}")
        
        actor = nn.Sequential(*layers)
        actor.eval()
        actor.to(self.device)
        
        return actor
    
    def reset(self):
        """重置episode状态"""
        pass
    
    def forward(
        self,
        obs: np.ndarray,  # [131] 观测向量（前20维有效）
    ) -> Tuple[float, float, float]:
        """
        Args:
            obs: 131维观测向量（前20维是state+path+command）
        
        Returns:
            (rudder_deg, stern_plane_deg, rpm)
        """
        
        if not self.policy_loaded:
            return (0.0, 0.0, 720.0)
        
        # 转为tensor
        obs_tensor = torch.from_numpy(obs).unsqueeze(0).to(self.device)  # [1, 131]
        
        # 应用normalization到前20维
        obs_normalized = obs_tensor.clone()
        obs_normalized[:, :20] = (obs_tensor[:, :20] - self.norm_mean) / (self.norm_std + self.norm_eps)
        
        # Actor forward pass
        with torch.no_grad():
            action = self.actor(obs_normalized)  # [1, 3]
        
        # 转为numpy
        action_np = action.squeeze(0).cpu().numpy()
        
        # 缩放到实际控制范围
        rudder_rad = float(action_np[0] * self.action_scale[0])
        stern_rad = float(action_np[1] * self.action_scale[1])
        rpm = float(action_np[2] * self.action_scale[2])
        
        # 转换为度数
        rudder_deg = np.degrees(rudder_rad)
        stern_deg = np.degrees(stern_rad)
        
        return (rudder_deg, stern_deg, rpm)


def load_normalized_policy(
    checkpoint_path: Path,
    device: str = "cpu",
) -> NormalizedPolicy:
    """加载带normalization的完整策略"""
    return NormalizedPolicy(checkpoint_path, device)


# 测试代码
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python policy_normalized.py <checkpoint_path>")
        sys.exit(1)
    
    checkpoint_path = Path(sys.argv[1])
    if not checkpoint_path.exists():
        print(f"Error: checkpoint not found: {checkpoint_path}")
        sys.exit(1)
    
    print("Testing normalized policy loader...")
    policy = load_normalized_policy(checkpoint_path)
    
    # 测试forward（使用真实的观测分布）
    # state: 位置接近训练分布均值
    obs = np.zeros(131, dtype=np.float32)
    obs[:12] = [15.0, 0.5, 134.0, 0.0, 0.01, 0.03, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0]  # state
    obs[12:17] = [0.0, 0.2, 0.0, 0.0, 0.0]  # path
    obs[17:20] = [0.01, 0.02, 1.5]  # command
    
    rudder, stern, rpm = policy.forward(obs)
    print(f"\nTest forward pass:")
    print(f"  Input: state≈training mean, path small errors")
    print(f"  Output: rudder={rudder:.2f}°, stern={stern:.2f}°, rpm={rpm:.0f}")
    print("✅ Normalized policy loader works!")
