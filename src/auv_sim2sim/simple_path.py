"""Simplified path projection for S1 straight-line scenario."""

import math
import torch
from dataclasses import dataclass


@dataclass
class SimpleProjection:
    """Simplified projection matching BatchedPathProjection interface."""
    horizontal_error_m: torch.Tensor
    vertical_error_m: torch.Tensor
    progress_m: torch.Tensor
    curvature_1_per_m: torch.Tensor
    point_ned_m: torch.Tensor
    tangent_ned: torch.Tensor
    
    @property
    def error_3d_m(self):
        return torch.sqrt(self.horizontal_error_m**2 + self.vertical_error_m**2)


class S1StraightPath:
    """S1 scenario: straight line from [0,0,-2] to [50,0,-2]."""
    
    def __init__(self, device='cpu'):
        self.start = torch.tensor([0.0, 0.0, -2.0], device=device)
        self.end = torch.tensor([50.0, 0.0, -2.0], device=device)
        self.direction = self.end - self.start
        self.length = torch.linalg.norm(self.direction)
        self.tangent = self.direction / self.length
        self.device = device
    
    def project(self, position, **kwargs):
        """Project position onto straight path.
        
        Args:
            position: (N, 3) tensor [x, y, z]
        
        Returns:
            SimpleProjection with path features
        """
        # Vector from start to current position
        rel = position - self.start
        
        # Progress along path (dot product with tangent)
        progress = torch.sum(rel * self.tangent, dim=1)
        progress = torch.clamp(progress, 0.0, self.length.item())
        
        # Closest point on path
        point_on_path = self.start + progress[:, None] * self.tangent
        
        # Error vector
        error_vec = position - point_on_path
        
        # Horizontal error (in XY plane, perpendicular to path)
        # For X-aligned path: horizontal error is just Y coordinate
        horizontal_error = error_vec[:, 1]  # Y deviation
        
        # Vertical error (Z direction)
        vertical_error = error_vec[:, 2]
        
        # Curvature is zero for straight line
        curvature = torch.zeros_like(progress)
        
        # Tangent is constant [1, 0, 0] for X-aligned path
        batch_size = position.shape[0]
        tangent_batch = self.tangent.unsqueeze(0).expand(batch_size, 3)
        
        return SimpleProjection(
            horizontal_error_m=horizontal_error,
            vertical_error_m=vertical_error,
            progress_m=progress,
            curvature_1_per_m=curvature,
            point_ned_m=point_on_path,
            tangent_ned=tangent_batch,
        )
    
    def total_length_m_for(self, batch_size):
        """Return total path length."""
        return self.length.expand(batch_size)
    
    def goal_ned_m_for(self, batch_size):
        """Return goal position."""
        return self.end.unsqueeze(0).expand(batch_size, 3)
    
    def point_at_s(self, s):
        """Return point at progress s along path."""
        s_clamped = torch.clamp(s, 0.0, self.length.item())
        return self.start + s_clamped[:, None] * self.tangent


def build_path_features_s1(position, attitude, device='cpu'):
    """Build 8D path features for S1 scenario.
    
    Args:
        position: (3,) or (N, 3) current position [x, y, z]
        attitude: (3,) or (N, 3) current attitude [roll, pitch, yaw]
        device: torch device
    
    Returns:
        (8,) or (N, 8) path features matching PC_PATH_DIM_V1 format:
        [horizontal_error, vertical_error, heading_error, pitch_error,
         progress_ratio, remaining_ratio, curvature, lookahead_heading_delta]
    """
    # Ensure batch dimension
    if position.dim() == 1:
        position = position.unsqueeze(0)
        attitude = attitude.unsqueeze(0)
        squeeze_output = True
    else:
        squeeze_output = False
    
    # Create path
    path = S1StraightPath(device=device)
    
    # Project onto path
    proj = path.project(position)
    
    # Path tangent is [1, 0, 0] for X-aligned path
    # Tangent heading = atan2(0, 1) = 0
    # Tangent pitch = atan2(0, 1) = 0
    tangent_heading = torch.zeros(position.shape[0], device=device)
    tangent_pitch = torch.zeros(position.shape[0], device=device)
    
    # Current heading and pitch from attitude
    # attitude = [roll, pitch, yaw]
    yaw = attitude[:, 2]
    pitch = attitude[:, 1]
    
    # Wrap angle to [-pi, pi]
    def wrap_angle(angle):
        return torch.atan2(torch.sin(angle), torch.cos(angle))
    
    heading_error = wrap_angle(tangent_heading - yaw)
    pitch_error = wrap_angle(tangent_pitch - pitch)
    
    # Progress and remaining ratio
    total_length = path.length
    progress_ratio = torch.clamp(proj.progress_m / total_length, 0.0, 1.0)
    remaining_ratio = 1.0 - progress_ratio
    
    # Lookahead (3m ahead)
    lookahead_m = 3.0
    lookahead_s = torch.clamp(proj.progress_m + lookahead_m, max=total_length.item())
    lookahead_point = path.point_at_s(lookahead_s)
    
    # Lookahead heading delta
    delta = lookahead_point - proj.point_ned_m
    delta_horizontal = torch.linalg.norm(delta[:, :2], dim=1)
    lookahead_heading = torch.where(
        delta_horizontal > 1e-9,
        torch.atan2(delta[:, 1], delta[:, 0]),
        tangent_heading,
    )
    lookahead_delta = wrap_angle(lookahead_heading - tangent_heading)
    
    # Stack features
    features = torch.stack([
        proj.horizontal_error_m,     # 0: signed_cross_track_m
        proj.vertical_error_m,        # 1: signed_vertical_error_m
        heading_error,                # 2: tangent_heading_error_rad
        pitch_error,                  # 3: tangent_pitch_error_rad
        progress_ratio,               # 4: progress_ratio
        remaining_ratio,              # 5: remaining_ratio
        proj.curvature_1_per_m,      # 6: curvature_1_per_m
        lookahead_delta,             # 7: lookahead_heading_delta_rad
    ], dim=1)
    
    if squeeze_output:
        features = features.squeeze(0)
    
    return features
