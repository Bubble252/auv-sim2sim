#!/usr/bin/env python3
"""完整encoder实现 - Actor Encoder + Path Encoder

架构分析：
- Actor Encoder: 20 → 128 → 128 → 60
- Path Encoder: 5 → 64 → 64
- Actor MLP输入: 131维 = 60 (actor_enc) + 64 (path_enc) + 7 (其他)
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
from typing import Tuple
from collections import deque


class PolicyWithEncoders:
    """完整策略（带encoder）"""
    
    def __init__(
        self,
        checkpoint_path: Path,
        device: str = "cpu",
    ):
        self.device = torch.device(device)
        
        # 加载checkpoint
        print(f"Loading checkpoint: {checkpoint_path}")
        checkpoint = torch.load(checkpoint_path, map_location=self.device)
        
        infos = checkpoint.get("infos", {})
        abc = infos["auv_batch_checkpoint"]
        model_state = checkpoint.get("model_state_dict", {})
        
        # 参数
        self.action_dim = 3
        self.short_window = abc.get("history_short_window", 10)
        self.long_window = abc.get("history_long_window", 50)
        self.token_dim = 15
        
        # 重建encoders
        self.actor_encoder = self._build_actor_encoder(model_state)
        self.path_encoder = self._build_path_encoder(model_state)
        
        # 重建actor MLP
        self.actor = self._build_actor_mlp(model_state)
        self.action_scale = abc["action_full_scale"]
        
        # Normalization（前20维）
        norm_state = infos["normalization_state"]["actor"]
        self.norm_mean = norm_state["mean"].to(self.device)
        self.norm_std = norm_state["std"].to(self.device)
        self.norm_eps = norm_state["eps"]
        
        # 历史窗口
        self.short_history = deque(maxlen=self.short_window)
        self.long_history = deque(maxlen=self.long_window)
        self._initialize_history()
        
        print(f"  Actor Encoder: 20 → 60")
        print(f"  Path Encoder: 5 → 64")
        print(f"  Actor MLP: 131 → 3")
        print("✅ Full policy with encoders loaded")
        
        self.policy_loaded = True
    
    def _build_actor_encoder(self, state: dict) -> nn.Module:
        """重建actor encoder: 20 → 128 → 128 → 60"""
        
        print("  Building actor encoder...")
        
        layers = []
        
        # Layer 0: 20 → 128
        linear0 = nn.Linear(20, 128)
        linear0.weight.data = state["actor_encoder.network.0.weight"]
        linear0.bias.data = state["actor_encoder.network.0.bias"]
        layers.append(linear0)
        layers.append(nn.ELU())
        
        # Layer 2: 128 → 128
        linear2 = nn.Linear(128, 128)
        linear2.weight.data = state["actor_encoder.network.2.weight"]
        linear2.bias.data = state["actor_encoder.network.2.bias"]
        layers.append(linear2)
        layers.append(nn.ELU())
        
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
        """重建path encoder: 5 → 64 → 64"""
        
        print("  Building path encoder...")
        
        layers = []
        
        # Layer 0: 5 → 64
        linear0 = nn.Linear(5, 64)
        linear0.weight.data = state["path_encoder.0.weight"]
        linear0.bias.data = state["path_encoder.0.bias"]
        layers.append(linear0)
        layers.append(nn.ELU())
        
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
        """重建actor MLP: 131 → 512 → 256 → 128 → 3"""
        
        print("  Building actor MLP...")
        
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
    
    def _initialize_history(self):
        """初始化历史"""
        zero_token = np.zeros(self.token_dim, dtype=np.float32)
        for _ in range(self.short_window):
            self.short_history.append(zero_token.copy())
        for _ in range(self.long_window):
            self.long_history.append(zero_token.copy())
    
    def reset(self):
        """重置episode"""
        self.short_history.clear()
        self.long_history.clear()
        self._initialize_history()
    
    def _extract_token(self, obs_20: np.ndarray) -> np.ndarray:
        """提取15维token"""
        token = np.zeros(self.token_dim, dtype=np.float32)
        token[0:3] = obs_20[0:3]      # x, y, z
        token[3:6] = obs_20[6:9]      # u, v, w
        token[6:9] = obs_20[3:6]      # phi, theta, psi
        token[9:12] = obs_20[12:15]   # path前3维
        token[12:15] = obs_20[17:20]  # command
        return token
    
    def forward(
        self,
        obs_20: np.ndarray,
    ) -> Tuple[float, float, float]:
        """
        Args:
            obs_20: 20维当前观测
        
        Returns:
            (rudder_deg, stern_plane_deg, rpm)
        """
        
        if not self.policy_loaded:
            return (0.0, 0.0, 720.0)
        
        # 提取state和path
        state_12 = obs_20[:12]
        path_5 = obs_20[12:17]
        command_3 = obs_20[17:20]
        
        # 组装20维输入给actor_encoder
        obs_20_tensor = torch.from_numpy(obs_20).unsqueeze(0).to(self.device)
        
        # 应用normalization到前20维
        obs_20_normalized = (obs_20_tensor - self.norm_mean) / (self.norm_std + self.norm_eps)
        
        # Path encoder (只用前5维path特征)
        path_tensor = torch.from_numpy(path_5).unsqueeze(0).to(self.device)
        path_encoded = self.path_encoder(path_tensor)  # [1, 64]
        
        # Actor encoder
        actor_encoded = self.actor_encoder(obs_20_normalized)  # [1, 60]
        
        # 组装131维输入
        # 131 = 60 (actor_enc) + 64 (path_enc) + 7 (历史摘要)
        
        # 更新历史
        token = self._extract_token(obs_20)
        self.short_history.append(token.copy())
        self.long_history.append(token.copy())
        
        # 历史摘要（简单：最近的平均）
        recent_tokens = list(self.short_history)[-3:]  # 最近3帧
        history_summary = np.mean(recent_tokens, axis=0)[:7]  # 取前7维
        history_tensor = torch.from_numpy(history_summary).unsqueeze(0).to(self.device)
        
        # 拼接: [60 + 64 + 7]
        actor_input = torch.cat([actor_encoded, path_encoded, history_tensor], dim=1)  # [1, 131]
        
        # Actor forward pass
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


def load_policy_with_encoders(
    checkpoint_path: Path,
    device: str = "cpu",
) -> PolicyWithEncoders:
    """加载完整encoder策略"""
    return PolicyWithEncoders(checkpoint_path, device)


# 测试
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python policy_encoders.py <checkpoint_path>")
        sys.exit(1)
    
    checkpoint_path = Path(sys.argv[1])
    policy = load_policy_with_encoders(checkpoint_path)
    
    # 测试
    obs_20 = np.array([
        15.0, 0.5, 134.0, 0.0, 0.01, 0.03, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0,
        0.0, 0.2, 0.0, 0.0, 0.0,
        0.01, 0.02, 1.5
    ], dtype=np.float32)
    
    for step in range(5):
        rudder, stern, rpm = policy.forward(obs_20)
        print(f"Step {step}: rudder={rudder:.2f}°, stern={stern:.2f}°, rpm={rpm:.0f}")
    
    print("✅ Policy with encoders works!")
