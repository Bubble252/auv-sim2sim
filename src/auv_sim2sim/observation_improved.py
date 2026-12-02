#!/usr/bin/env python3
"""改进版观测准备 - 添加path和command信息

观测结构（131维输入）：
- state: 12维 [x, y, z, phi, theta, psi, p, q, r, u, v, w]
- path: 5维 [cross_track, vertical_error, heading_error, pitch_error, lookahead]
- command: 3维 [psi_d, theta_d, u_d]
- 总计: 20维真实信息 + 111维填零
"""

import numpy as np
from typing import Tuple


def prepare_observation_with_path(
    state: np.ndarray,  # [x, y, z, roll, pitch, yaw, u, v, w, p, q, r]
    target_position: np.ndarray = None,  # [x_goal, y_goal, z_goal]
    command_speed: float = 1.5,
) -> np.ndarray:
    """准备包含path和command的观测向量
    
    Args:
        state: 12维state向量
        target_position: 目标位置（如果None，假设直线前进）
        command_speed: 期望速度
    
    Returns:
        131维观测向量
    """
    
    if state.shape[0] != 12:
        raise ValueError(f"Expected 12-dim state, got {state.shape[0]}")
    
    # 提取state信息
    x, y, z = state[0], state[1], state[2]
    roll, pitch, yaw = state[3], state[4], state[5]
    u, v, w = state[6], state[7], state[8]
    
    # 计算path特征（简化版：假设目标是沿x轴前进）
    if target_position is None:
        # 默认：沿x轴前进，保持当前深度
        target_x = x + 100.0  # 目标在前方100m
        target_y = 0.0
        target_z = z  # 保持当前深度
    else:
        target_x, target_y, target_z = target_position
    
    # 计算路径误差
    dx = target_x - x
    dy = target_y - y
    dz = target_z - z
    
    # Cross-track error（横向偏差）
    cross_track = dy  # 简化：假设路径沿x轴
    
    # Vertical error（垂直偏差）
    vertical_error = dz
    
    # Heading error（航向误差）
    desired_heading = np.arctan2(dy, dx)
    heading_error = desired_heading - yaw
    # 归一化到[-π, π]
    heading_error = np.arctan2(np.sin(heading_error), np.cos(heading_error))
    
    # Pitch error（俯仰误差）
    horizontal_dist = np.sqrt(dx**2 + dy**2)
    desired_pitch = np.arctan2(-dz, horizontal_dist) if horizontal_dist > 0.1 else 0.0
    pitch_error = desired_pitch - pitch
    pitch_error = np.arctan2(np.sin(pitch_error), np.cos(pitch_error))
    
    # Lookahead heading delta（前视航向变化）
    # 简化：假设无曲率
    lookahead_delta = 0.0
    
    # 组装path特征 [5维]
    path_features = np.array([
        cross_track,
        vertical_error,
        heading_error,
        pitch_error,
        lookahead_delta,
    ], dtype=np.float32)
    
    # 组装command特征 [3维]
    command_features = np.array([
        desired_heading,  # psi_d
        desired_pitch,    # theta_d
        command_speed,    # u_d
    ], dtype=np.float32)
    
    # 组装完整观测 [131维]
    obs = np.zeros(131, dtype=np.float32)
    
    # 前12维: state
    obs[:12] = state
    
    # 12-17维: path (5维)
    obs[12:17] = path_features
    
    # 17-20维: command (3维)
    obs[17:20] = command_features
    
    # 剩余维度保持为零（历史窗口等）
    
    return obs


# 测试代码
if __name__ == "__main__":
    # 测试观测准备
    state = np.array([10.0, 0.5, -2.0, 0.0, 0.1, 0.05, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    
    obs = prepare_observation_with_path(state)
    
    print("Test observation preparation:")
    print(f"  State (12): {obs[:12]}")
    print(f"  Path (5): {obs[12:17]}")
    print(f"  Command (3): {obs[17:20]}")
    print(f"  Total shape: {obs.shape}")
    print(f"  Non-zero elements: {np.count_nonzero(obs)}/131")
    print("✅ Observation preparation works!")
