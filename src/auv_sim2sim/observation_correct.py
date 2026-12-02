"""Observation builder with correct 12+5+3 schema."""

import torch
from typing import Tuple, Optional, Dict
from .path import (
    StraightLinePath,
    build_pc_path_features,
    get_s1_path,
    get_held_out_path,
    DEFAULT_LOOKAHEAD_M,
)


# Constants (遵循 CODE_STYLE.md)
DEFAULT_DESIRED_SPEED_MS = 1.5  # 默认期望速度（米/秒）
NORMALIZATION_EPSILON = 0.01    # 归一化数值稳定性阈值


class ObservationBuilderCorrect:
    """Build correct observations: state(12) + path(5) + command(3)."""

    def __init__(self, device: str = 'cpu', scenario: str = 'S1'):
        """Initialize observation builder.

        Args:
            device: torch device
            scenario: Scenario name ('S1', 'S2', 'held_out')
        """
        self.device = device
        self.scenario = scenario

        # Initialize reference path based on scenario
        if scenario == 'S1':
            self.path = get_s1_path(device=device)
        elif scenario == 'held_out':
            self.path = get_held_out_path(device=device)
        elif scenario == 'S2':
            # S2 uses S1 path for now (can extend to waypoint path later)
            self.path = get_s1_path(device=device)
        else:
            raise ValueError(f"Unknown scenario: {scenario}")

    def build_state_12d(self,
                       position: Tuple[float, float, float],
                       attitude: Tuple[float, float, float],
                       angular_rate: Tuple[float, float, float],
                       velocity: Tuple[float, float, float]) -> torch.Tensor:
        """Build 12-dim state vector.

        Args:
            position: (x, y, z) in meters
            attitude: (phi, theta, psi) in radians
            angular_rate: (p, q, r) in rad/s
            velocity: (u, v, w) in m/s (body frame)

        Returns:
            (12,) state tensor: [x, y, z, phi, theta, psi, p, q, r, u, v, w]
        """
        x, y, z = position
        phi, theta, psi = attitude
        p, q, r = angular_rate
        u, v, w = velocity

        state = torch.tensor([
            x, y, z,              # 0-2: position
            phi, theta, psi,      # 3-5: attitude (Euler angles)
            p, q, r,              # 6-8: angular_rate
            u, v, w,              # 9-11: velocity (body frame)
        ], dtype=torch.float32, device=self.device)

        return state

    def build_path_5d(self,
                     position: Tuple[float, float, float],
                     attitude: Tuple[float, float, float]) -> torch.Tensor:
        """Build 5-dim path features using complete path projection.

        Args:
            position: (x, y, z) in meters
            attitude: (phi, theta, psi) in radians

        Returns:
            (5,) path features:
              [0]: signed_cross_track_m
              [1]: signed_vertical_error_m
              [2]: tangent_heading_error_rad
              [3]: tangent_pitch_error_rad
              [4]: lookahead_heading_delta_rad
        """
        pos_t = torch.tensor(position, dtype=torch.float32, device=self.device)
        att_t = torch.tensor(attitude, dtype=torch.float32, device=self.device)

        # Project onto reference path
        projection = self.path.project(pos_t)

        # Build 8D path features
        path_8d = build_pc_path_features(
            projection=projection,
            attitude=att_t,
            path=self.path,
            lookahead_m=DEFAULT_LOOKAHEAD_M,
        )

        # Extract 5D features (indices 0,1,2,3,7 from 8D)
        # This matches PC_PATH_SAFE_FEATURE_INDICES from auv-local
        path_5d = torch.stack([
            path_8d[0],  # signed_cross_track_m
            path_8d[1],  # signed_vertical_error_m
            path_8d[2],  # tangent_heading_error_rad
            path_8d[3],  # tangent_pitch_error_rad
            path_8d[7],  # lookahead_heading_delta_rad
        ])

        return path_5d

    def build_command_3d(self,
                        heading_d: float,
                        pitch_d: float,
                        speed_d: float) -> torch.Tensor:
        """Build 3-dim command vector.

        Args:
            heading_d: desired heading (psi_d) in radians
            pitch_d: desired pitch (theta_d) in radians
            speed_d: desired speed (u_d) in m/s

        Returns:
            (3,) command tensor [psi_d, theta_d, u_d]
        """
        return torch.tensor([heading_d, pitch_d, speed_d],
                          dtype=torch.float32, device=self.device)

    def build_observation(self,
                         position: Tuple[float, float, float],
                         attitude: Tuple[float, float, float],
                         angular_rate: Tuple[float, float, float],
                         velocity: Tuple[float, float, float],
                         heading_d: float = 0.0,
                         pitch_d: float = 0.0,
                         speed_d: float = DEFAULT_DESIRED_SPEED_MS) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Build complete observation.

        Args:
            position: (x, y, z) in meters
            attitude: (phi, theta, psi) in radians
            angular_rate: (p, q, r) in rad/s
            velocity: (u, v, w) in m/s
            heading_d: desired heading in radians
            pitch_d: desired pitch in radians
            speed_d: desired speed in m/s

        Returns:
            state_12d: (12,) state vector
            path_5d: (5,) path features
            command_3d: (3,) command vector
        """
        state_12d = self.build_state_12d(position, attitude, angular_rate, velocity)
        path_5d = self.build_path_5d(position, attitude)
        command_3d = self.build_command_3d(heading_d, pitch_d, speed_d)

        return state_12d, path_5d, command_3d


class GroupNormalizer:
    """Group-wise normalization for PC observations."""

    def __init__(self,
                 norm_state_mean: torch.Tensor,
                 norm_state_std: torch.Tensor,
                 norm_path_mean: torch.Tensor,
                 norm_path_std: torch.Tensor,
                 norm_command_mean: torch.Tensor,
                 norm_command_std: torch.Tensor,
                 eps: float = NORMALIZATION_EPSILON,
                 device: str = 'cpu'):
        """Initialize group normalizer.

        Args:
            norm_state_mean: (12,) mean for state
            norm_state_std: (12,) std for state
            norm_path_mean: (5,) mean for path
            norm_path_std: (5,) std for path
            norm_command_mean: (3,) mean for command
            norm_command_std: (3,) std for command
            eps: small constant for numerical stability
            device: torch device
        """
        self.device = device
        self.eps = eps

        self.state_mean = norm_state_mean.to(device)
        self.state_std = norm_state_std.to(device)

        self.path_mean = norm_path_mean.to(device)
        self.path_std = norm_path_std.to(device)

        self.command_mean = norm_command_mean.to(device)
        self.command_std = norm_command_std.to(device)

    def normalize(self, state_12d: torch.Tensor, path_5d: torch.Tensor, command_3d: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Apply group-wise normalization.

        Args:
            state_12d: (12,) state
            path_5d: (5,) path
            command_3d: (3,) command

        Returns:
            norm_state: (12,) normalized state
            norm_path: (5,) normalized path
            norm_command: (3,) normalized command
        """
        norm_state = (state_12d - self.state_mean) / (self.state_std + self.eps)
        norm_path = (path_5d - self.path_mean) / (self.path_std + self.eps)
        norm_command = (command_3d - self.command_mean) / (self.command_std + self.eps)

        return norm_state, norm_path, norm_command


__all__ = ['ObservationBuilderCorrect', 'GroupNormalizer']
