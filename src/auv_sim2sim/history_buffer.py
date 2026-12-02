#!/usr/bin/env python3
"""历史窗口缓存 - PC ALOS策略的时序记忆

实现10+50帧历史窗口：
- Short window: 10 frames × 15-dim tokens = 150维
- Long window: 50 frames × 15-dim tokens = 750维
- Total: 900维历史特征
"""

import numpy as np
from collections import deque
from typing import Optional


def extract_token_from_obs(obs_20: np.ndarray) -> np.ndarray:
    """从20维观测提取15维token
    
    Token结构（基于PC ALOS架构推测）：
    - Position: [x, y, z] (3维)
    - Velocity: [u, v, w] (3维)
    - Attitude: [phi, theta, psi] (3维)
    - Path errors: [cross_track, vertical_error, heading_error] (3维)
    - Command: [psi_d, theta_d, u_d] (3维)
    
    Args:
        obs_20: 20维观测 [state(12) + path(5) + command(3)]
    
    Returns:
        15维token
    """
    if obs_20.shape[0] < 20:
        raise ValueError(f"Expected >=20-dim obs, got {obs_20.shape[0]}")
    
    token = np.zeros(15, dtype=np.float32)
    
    # Position (0-3)
    token[0:3] = obs_20[0:3]  # x, y, z
    
    # Velocity (3-6)
    token[3:6] = obs_20[6:9]  # u, v, w from state
    
    # Attitude (6-9)
    token[6:9] = obs_20[3:6]  # phi, theta, psi from state
    
    # Path errors (9-12) - 只用前3维
    token[9:12] = obs_20[12:15]  # cross_track, vertical_error, heading_error
    
    # Command (12-15)
    token[12:15] = obs_20[17:20]  # psi_d, theta_d, u_d
    
    return token


class HistoryBuffer:
    """历史窗口缓存
    
    维护两个滑动窗口：
    - Short: 最近10帧，stride=1
    - Long: 最近50帧，stride=1
    """
    
    def __init__(
        self,
        short_window: int = 10,
        long_window: int = 50,
        token_dim: int = 15,
    ):
        self.short_window = short_window
        self.long_window = long_window
        self.token_dim = token_dim
        
        self.short_history = deque(maxlen=short_window)
        self.long_history = deque(maxlen=long_window)
        
        # 用零token初始化（episode开始时的填充）
        self._initialize_with_zeros()
    
    def _initialize_with_zeros(self):
        """用零token填充历史窗口"""
        zero_token = np.zeros(self.token_dim, dtype=np.float32)
        for _ in range(self.short_window):
            self.short_history.append(zero_token.copy())
        for _ in range(self.long_window):
            self.long_history.append(zero_token.copy())
    
    def reset(self):
        """重置历史窗口（新episode开始）"""
        self.short_history.clear()
        self.long_history.clear()
        self._initialize_with_zeros()
    
    def add_frame(self, token: np.ndarray):
        """添加新帧到历史窗口
        
        Args:
            token: 15维token
        """
        if token.shape[0] != self.token_dim:
            raise ValueError(f"Expected {self.token_dim}-dim token, got {token.shape[0]}")
        
        # 添加到两个窗口
        self.short_history.append(token.copy())
        self.long_history.append(token.copy())
    
    def get_flat_history(self) -> np.ndarray:
        """获取扁平化的历史向量
        
        Returns:
            900维向量 [short(150) + long(750)]
        """
        # Short history: 10 × 15 = 150
        short_flat = np.concatenate(list(self.short_history), axis=0)
        
        # Long history: 50 × 15 = 750
        long_flat = np.concatenate(list(self.long_history), axis=0)
        
        # 组合: 150 + 750 = 900
        return np.concatenate([short_flat, long_flat], axis=0)
    
    def __len__(self):
        """返回当前short history长度"""
        return len(self.short_history)


# 测试代码
if __name__ == "__main__":
    print("Testing HistoryBuffer...")
    
    # 创建buffer
    buffer = HistoryBuffer(short_window=10, long_window=50, token_dim=15)
    print(f"✅ Buffer created: short={buffer.short_window}, long={buffer.long_window}")
    
    # 测试初始状态
    history = buffer.get_flat_history()
    print(f"✅ Initial history shape: {history.shape} (expected: 900)")
    assert history.shape[0] == 900, f"Wrong shape: {history.shape}"
    
    # 测试添加帧
    for i in range(20):
        token = np.ones(15, dtype=np.float32) * i
        buffer.add_frame(token)
    
    history = buffer.get_flat_history()
    print(f"✅ After 20 frames: shape={history.shape}")
    
    # 测试token提取
    obs_20 = np.arange(20, dtype=np.float32)
    token = extract_token_from_obs(obs_20)
    print(f"✅ Token extraction: shape={token.shape} (expected: 15)")
    assert token.shape[0] == 15, f"Wrong token shape: {token.shape}"
    
    # 测试reset
    buffer.reset()
    history = buffer.get_flat_history()
    assert np.allclose(history, 0.0), "Reset failed"
    print(f"✅ Reset works")
    
    print("\n✅ All tests passed!")
