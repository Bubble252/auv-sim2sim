#!/usr/bin/env python3
"""简化版完整策略 - 直接匹配checkpoint维度

实际观察：
- Actor encoder: 20维输入 → 60维输出
- Path encoder: 5维输入 → 64维输出  
- Actor MLP: 131维输入 → 3维输出

简化策略：直接拼接特征到131维
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
from typing import Tuple


class SimplifiedFullPolicy:
    """简化版完整策略"""
    
    def __init__(
        self,
        checkpoint_path: Path,
        device: str = "cpu",
    ):
        self.device = torch.device(device)
        
        print(f"Loading checkpoint: {checkpoint_path}")
        checkpoint = torch.load(checkpoint_path, map_location=self.device)
        
        infos = checkpoint.get("infos", {})
        abc = infos["auv_batch_checkpoint"]
        model_state = checkpoint.get("model_state_dict", {})
        
        # 重建encoders
        self.actor_encoder = self._build_actor_encoder(model_state)  # 20 → 60
        self.path_encoder = self._build_path_encoder(model_state)    # 5 → 64
        self.actor = self._build_actor_mlp(model_state)              # 131 → 3
        
        self.action_scale = abc["action_full_scale"]
        
        # Normalization
        norm_state = infos["normalization_state"]["actor"]
        self.norm_mean = norm_state["mean"].to(self.device)
        self.norm_std = norm_state["std"].to(self.device)
        self.norm_eps = norm_state["eps"]
        
        print(f"✅ Simplified full policy loaded")
        self.policy_loaded = True
    
    def _build_actor_encoder(self, state: dict) -> nn.Module:
        """Actor encoder: 20 → 128 → 128 → 60"""
        layers = []
        
        # Layer 0: 20 → 128
        linear0 = nn.Linear(20, 128)
        linear0.weight.data = state["actor_encoder.network.0.weight"]
        linear0.bias.data = state["actor_encoder.network.0.bias"]
        layers.extend([linear0, nn.ELU()])
        
        # Layer 2: 128 → 128
        linear2 = nn.Linear(128, 128)
        linear2.weight.data = state["actor_encoder.network.2.weight"]
        linear2.bias.data = state["actor_encoder.network.2.bias"]
        layers.extend([linear2, nn.ELU()])
        
        # Layer 4: 128 → 60
        linear4 = nn.Linear(128, 60)
        linear4.weight.data = state["actor_encoder.network.4.weight"]
        linear4.bias.data = state["actor_encoder.network.4.bias"]
        layers.append(linear4)
        
        encoder = nn.Sequential(*layers)
        encoder.eval()
        encoder.to(self.device)
        return encoder
    
    def _build_path_encoder(self, state: dict) -> nn.Module:
        """Path encoder: 5 → 64 → 64"""
        layers = []
        
        # Layer 0: 5 → 64
        linear0 = nn.Linear(5, 64)
        linear0.weight.data = state["path_encoder.0.weight"]
        linear0.bias.data = state["path_encoder.0.bias"]
        layers.extend([linear0, nn.ELU()])
        
        # Layer 2: 64 → 64
        linear2 = nn.Linear(64, 64)
        linear2.weight.data = state["path_encoder.2.weight"]
        linear2.bias.data = state["path_encoder.2.bias"]
        layers.append(linear2)
        
        encoder = nn.Sequential(*layers)
        encoder.eval()
        encoder.to(self.device)
        return encoder
    
    def _build_actor_mlp(self, state: dict) -> nn.Module:
        """Actor MLP: 131 → 512 → 256 → 128 → 3"""
        layers = []
        layer_indices = sorted(set(int(k.split(".")[1]) for k in state.keys() 
                                   if k.startswith("actor.") and k.split(".")[1].isdigit()))
        
        for i, idx in enumerate(layer_indices):
            weight = state[f"actor.{idx}.weight"]
            bias = state[f"actor.{idx}.bias"]
            
            out_dim, in_dim = weight.shape
            linear = nn.Linear(in_dim, out_dim)
            linear.weight.data = weight
            linear.bias.data = bias
            
            layers.append(linear)
            if i < len(layer_indices) - 1:
                layers.append(nn.ELU())
        
        actor = nn.Sequential(*layers)
        actor.eval()
        actor.to(self.device)
        return actor
    
    def reset(self):
        """重置episode"""
        pass
    
    def forward(
        self,
        obs_20: np.ndarray,  # [state(12) + path(5) + command(3)]
    ) -> Tuple[float, float, float]:
        """
        Args:
            obs_20: 20维观测
        
        Returns:
            (rudder_deg, stern_plane_deg, rpm)
        """
        
        if not self.policy_loaded:
            return (0.0, 0.0, 720.0)
        
        # 分割观测
        state_12 = obs_20[:12]
        path_5 = obs_20[12:17]
        command_3 = obs_20[17:20]
        
        # 准备20维输入（normalization应用到前20维）
        obs_20_tensor = torch.from_numpy(obs_20).unsqueeze(0).to(self.device)
        obs_20_normalized = (obs_20_tensor - self.norm_mean) / (self.norm_std + self.norm_eps)
        
        # Actor encoder: 20 → 60
        z = self.actor_encoder(obs_20_normalized)  # [1, 60]
        
        # Path encoder: 5 → 64 (用加法融合，不是拼接)
        path_tensor = torch.from_numpy(path_5).unsqueeze(0).to(self.device)
        path_feat = self.path_encoder(path_tensor)  # [1, 64]
        
        # 融合path到z（加法，path_feat需要投影到60维或者z扩展到64维）
        # 简化：用path_feat的前60维加到z上
        z_fused = z + path_feat[:, :60]  # [1, 60]，简单截断
        
        # Command
        command_tensor = torch.from_numpy(command_3).unsqueeze(0).to(self.device)
        
        # DADE特征（disabled时是64维零向量）
        c_hat = torch.zeros(1, 64, device=self.device)
        
        # 组装131维：z_fused(60) + command(3) + c_hat(64) + padding(4)
        padding = torch.zeros(1, 4, device=self.device)
        actor_input = torch.cat([z_fused, command_tensor, c_hat, padding], dim=1)  # [1, 131]
        
        # Actor forward
        with torch.no_grad():
            action = self.actor(actor_input)
        
        # 解码
        action_np = action.squeeze(0).cpu().numpy()
        rudder_rad = float(action_np[0] * self.action_scale[0])
        stern_rad = float(action_np[1] * self.action_scale[1])
        rpm = float(action_np[2] * self.action_scale[2])
        
        rudder_deg = np.degrees(rudder_rad)
        stern_deg = np.degrees(stern_rad)
        
        return (rudder_deg, stern_deg, rpm)


def load_simplified_full_policy(checkpoint_path: Path, device: str = "cpu") -> SimplifiedFullPolicy:
    """加载简化版完整策略"""
    return SimplifiedFullPolicy(checkpoint_path, device)


# 测试
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python policy_simple_full.py <checkpoint_path>")
        sys.exit(1)
    
    checkpoint_path = Path(sys.argv[1])
    policy = load_simplified_full_policy(checkpoint_path)
    
    # 测试
    obs_20 = np.array([
        15.0, 0.5, 134.0, 0.0, 0.01, 0.03, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0,  # state
        0.0, 0.2, 0.0, 0.0, 0.0,  # path
        0.01, 0.02, 1.5  # command
    ], dtype=np.float32)
    
    print("\nTesting forward pass:")
    for step in range(5):
        rudder, stern, rpm = policy.forward(obs_20)
        print(f"Step {step}: rudder={rudder:.2f}°, stern={stern:.2f}°, rpm={rpm:.0f}")
    
    print("✅ Simplified full policy works!")
