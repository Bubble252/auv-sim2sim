"""Observation builder for 920-dim PC observations."""

import torch
from typing import Tuple, Optional
from .simple_path import build_path_features_s1


class ObservationBuilder:
    """Build 920-dim observations for PC policy."""
    
    def __init__(self, device: str = 'cpu', 
                 norm_mean: Optional[torch.Tensor] = None,
                 norm_std: Optional[torch.Tensor] = None):
        """Initialize observation builder.
        
        Args:
            device: torch device
            norm_mean: (20,) normalization mean (optional)
            norm_std: (20,) normalization std (optional)
        """
        self.device = device
        self.target_speed = 1.5  # m/s
        self.norm_mean = norm_mean.to(device) if norm_mean is not None else None
        self.norm_std = norm_std.to(device) if norm_std is not None else None
    
    def build_state_20d(self, 
                       position: Tuple[float, float, float],
                       attitude: Tuple[float, float, float],
                       angular_rate: Tuple[float, float, float],
                       velocity: Tuple[float, float, float],
                       target_heading: float = 0.0,
                       target_pitch: float = 0.0,
                       target_speed: float = 1.5,
                       path_length: float = 50.0) -> torch.Tensor:
        """Build 20-dim state vector.
        
        Args:
            position: (x, y, z) in meters
            attitude: (roll, pitch, yaw) in radians
            angular_rate: (p, q, r) in rad/s
            velocity: (u, v, w) in m/s (body frame)
            target_heading: target heading in radians
            target_pitch: target pitch in radians
            target_speed: target speed in m/s
            path_length: total path length for progress calculation
            
        Returns:
            (20,) state tensor:
              [0-2]: position
              [3-5]: attitude
              [6-8]: angular_rate
              [9-11]: velocity
              [12-14]: target_command (heading, pitch, speed)
              [15-17]: command_error (heading, pitch, speed)
              [18-19]: path progress (progress_ratio, remaining_ratio)
        """
        x, y, z = position
        roll, pitch, yaw = attitude
        p, q, r = angular_rate
        u, v, w = velocity
        
        # Command errors
        heading_error = target_heading - yaw
        pitch_error = target_pitch - pitch
        speed_error = target_speed - u
        
        # Path progress (简化：x坐标 / 路径长度)
        progress = x / path_length
        remaining = 1.0 - progress
        
        state = torch.tensor([
            x, y, z,                                      # 0-2: position
            roll, pitch, yaw,                            # 3-5: attitude
            p, q, r,                                     # 6-8: angular_rate
            u, v, w,                                     # 9-11: velocity
            target_heading, target_pitch, target_speed,  # 12-14: target_command
            heading_error, pitch_error, speed_error,     # 15-17: command_error
            progress, remaining,                          # 18-19: path_progress
        ], dtype=torch.float32, device=self.device)
        
        # Apply empirical normalization if available
        if self.norm_mean is not None and self.norm_std is not None:
            state = (state - self.norm_mean) / (self.norm_std + 1e-8)
        
        return state
    
    def build_path_5d(self,
                     position: Tuple[float, float, float],
                     attitude: Tuple[float, float, float]) -> torch.Tensor:
        """Build 5-dim path features (first 5 of 8-dim features).
        
        Args:
            position: (x, y, z) in meters
            attitude: (roll, pitch, yaw) in radians
            
        Returns:
            (5,) path features:
              [0]: horizontal_error_m (cross-track)
              [1]: vertical_error_m
              [2]: tangent_heading_error_rad
              [3]: tangent_pitch_error_rad
              [4]: progress_ratio
        """
        pos_t = torch.tensor(position, dtype=torch.float32, device=self.device)
        att_t = torch.tensor(attitude, dtype=torch.float32, device=self.device)
        
        # Get 8-dim path features, take first 5
        path_8d = build_path_features_s1(pos_t, att_t, device=self.device)
        path_5d = path_8d[:5]
        
        return path_5d
    
    def build_command(self,
                     target_heading: float = 0.0,
                     target_pitch: float = 0.0,
                     target_speed: float = 1.5) -> torch.Tensor:
        """Build 3-dim command vector.
        
        Args:
            target_heading: target heading in radians
            target_pitch: target pitch in radians
            target_speed: target speed in m/s
            
        Returns:
            (3,) command tensor
        """
        return torch.tensor([target_heading, target_pitch, target_speed],
                          dtype=torch.float32, device=self.device)
    
    def build_observation(self,
                         position: Tuple[float, float, float],
                         attitude: Tuple[float, float, float],
                         angular_rate: Tuple[float, float, float],
                         velocity: Tuple[float, float, float],
                         target_heading: float = 0.0,
                         target_pitch: float = 0.0,
                         target_speed: float = 1.5,
                         path_length: float = 50.0) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Build complete observation for policy.
        
        Args:
            position: (x, y, z) in meters
            attitude: (roll, pitch, yaw) in radians
            angular_rate: (p, q, r) in rad/s
            velocity: (u, v, w) in m/s
            target_heading: target heading in radians
            target_pitch: target pitch in radians
            target_speed: target speed in m/s
            path_length: total path length
            
        Returns:
            state_20d: (20,) state vector
            path_5d: (5,) path features
            command_3d: (3,) command vector
        """
        state_20d = self.build_state_20d(
            position, attitude, angular_rate, velocity,
            target_heading, target_pitch, target_speed, path_length
        )
        
        path_5d = self.build_path_5d(position, attitude)
        
        command_3d = self.build_command(target_heading, target_pitch, target_speed)
        
        return state_20d, path_5d, command_3d


__all__ = ['ObservationBuilder']
