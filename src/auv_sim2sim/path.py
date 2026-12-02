"""Reference path and projection for Sim2Sim evaluation.

Provides path projection compatible with auv-local/pc_path.py interface.
Supports S1 (straight), S2 (waypoints), and held_out scenarios.
"""

from __future__ import annotations
import torch
from torch import Tensor
from typing import Tuple
from dataclasses import dataclass


# Constants (遵循 CODE_STYLE.md 和 CODE_INTERFACE_CONTRACT.md)
DEFAULT_LOOKAHEAD_M = 3.0  # 默认前瞻距离（米），与 auv-local 保持一致
NUMERICAL_EPSILON = 1e-9   # 数值稳定性阈值，防止除零错误


@dataclass
class PathProjection:
    """Path projection result, compatible with BatchedPathProjection."""

    horizontal_error_m: Tensor  # (N,) signed cross-track error
    vertical_error_m: Tensor    # (N,) signed vertical error
    progress_m: Tensor          # (N,) progress along path
    curvature_1_per_m: Tensor   # (N,) path curvature
    point_ned_m: Tensor         # (N, 3) closest point on path
    tangent_ned: Tensor         # (N, 3) path tangent vector

    @property
    def error_3d_m(self) -> Tensor:
        """3D distance from path."""
        return torch.sqrt(self.horizontal_error_m**2 + self.vertical_error_m**2)


class StraightLinePath:
    """Straight-line reference path.

    Used for S1 and held_out scenarios (both are straight segments).

    Attributes:
        start_ned_m: Start position [x, y, z] in meters (NED frame)
        end_ned_m: End position [x, y, z] in meters (NED frame)
        length_m: Total path length in meters
    """

    def __init__(self,
                 start_ned_m: Tuple[float, float, float],
                 end_ned_m: Tuple[float, float, float],
                 device: str = 'cpu'):
        """Initialize straight-line path.

        Args:
            start_ned_m: Start position (x, y, z) in meters
            end_ned_m: End position (x, y, z) in meters
            device: torch device
        """
        self.device = device
        self.start = torch.tensor(start_ned_m, dtype=torch.float32, device=device)
        self.end = torch.tensor(end_ned_m, dtype=torch.float32, device=device)

        direction = self.end - self.start
        self.length_m = torch.linalg.norm(direction).item()

        if self.length_m < NUMERICAL_EPSILON:
            raise ValueError("Path length must be positive")

        self.tangent_unit = direction / self.length_m

    def project(self, position_ned_m: Tensor) -> PathProjection:
        """Project position(s) onto straight path.

        Args:
            position_ned_m: (N, 3) or (3,) position tensor [x, y, z]

        Returns:
            PathProjection with all features
        """
        # Ensure batch dimension
        if position_ned_m.ndim == 1:
            position_ned_m = position_ned_m.unsqueeze(0)
            squeeze_output = True
        else:
            squeeze_output = False

        batch_size = position_ned_m.shape[0]

        # Vector from start to current position
        rel = position_ned_m - self.start

        # Progress along path (dot product with unit tangent)
        progress = torch.sum(rel * self.tangent_unit, dim=1)
        progress = torch.clamp(progress, 0.0, self.length_m)

        # Closest point on path
        point_on_path = self.start + progress[:, None] * self.tangent_unit

        # Error vector from path to position
        error_vec = position_ned_m - point_on_path

        # Decompose into horizontal and vertical components
        # Horizontal: perpendicular to path in XY plane
        # Vertical: Z component

        # For arbitrary path direction, compute horizontal cross-track error
        # using cross product in horizontal plane
        tangent_xy = self.tangent_unit[:2]
        tangent_xy_norm = torch.linalg.norm(tangent_xy)

        if tangent_xy_norm > NUMERICAL_EPSILON:
            # Signed cross-track: positive = right of path
            # cross product: tangent_xy × error_xy gives signed distance
            horizontal_error = (
                tangent_xy[0] * error_vec[:, 1] - tangent_xy[1] * error_vec[:, 0]
            ) / tangent_xy_norm
        else:
            # Vertical path, use XY distance
            horizontal_error = torch.linalg.norm(error_vec[:, :2], dim=1)

        vertical_error = error_vec[:, 2]

        # Curvature is zero for straight line
        curvature = torch.zeros(batch_size, device=self.device)

        # Tangent is constant for straight line
        tangent_batch = self.tangent_unit.unsqueeze(0).expand(batch_size, 3)

        result = PathProjection(
            horizontal_error_m=horizontal_error,
            vertical_error_m=vertical_error,
            progress_m=progress,
            curvature_1_per_m=curvature,
            point_ned_m=point_on_path,
            tangent_ned=tangent_batch,
        )

        if squeeze_output:
            result.horizontal_error_m = result.horizontal_error_m.squeeze(0)
            result.vertical_error_m = result.vertical_error_m.squeeze(0)
            result.progress_m = result.progress_m.squeeze(0)
            result.curvature_1_per_m = result.curvature_1_per_m.squeeze(0)
            result.point_ned_m = result.point_ned_m.squeeze(0)
            result.tangent_ned = result.tangent_ned.squeeze(0)

        return result

    def total_length_m_for(self, batch_size: int) -> Tensor:
        """Get total path length for batch.

        Args:
            batch_size: Number of samples

        Returns:
            (N,) tensor of path length
        """
        return torch.full((batch_size,), self.length_m, device=self.device)

    def goal_ned_m_for(self, batch_size: int) -> Tensor:
        """Get goal position for batch.

        Args:
            batch_size: Number of samples

        Returns:
            (N, 3) tensor of goal positions
        """
        return self.end.unsqueeze(0).expand(batch_size, 3)

    def point_at_s(self, progress_m: Tensor) -> Tensor:
        """Get point(s) at given progress along path.

        Args:
            progress_m: (N,) progress values in meters

        Returns:
            (N, 3) positions on path
        """
        if progress_m.ndim == 0:
            progress_m = progress_m.unsqueeze(0)
            squeeze_output = True
        else:
            squeeze_output = False

        clamped = torch.clamp(progress_m, 0.0, self.length_m)
        points = self.start + clamped[:, None] * self.tangent_unit

        if squeeze_output:
            points = points.squeeze(0)

        return points


def wrap_angle(angle: Tensor) -> Tensor:
    """Wrap angle to [-pi, pi].

    Args:
        angle: Input angle(s) in radians

    Returns:
        Wrapped angle(s)
    """
    return torch.atan2(torch.sin(angle), torch.cos(angle))


def build_pc_path_features(
    projection: PathProjection,
    attitude: Tensor,
    path: StraightLinePath,
    lookahead_m: float = 3.0,
) -> Tensor:
    """Build path features matching auv-local PC_PATH_DIM_V1 (8D) format.

    Implements the core logic from auv_lowlevel.batch.pc_path.build_pc_path_features.

    Args:
        projection: Path projection result
        attitude: (N, 3) or (3,) attitude [roll, pitch, yaw] in radians
        path: Reference path object
        lookahead_m: Lookahead distance in meters (default: 3.0)

    Returns:
        (N, 8) or (8,) path features:
          [0] signed_cross_track_m
          [1] signed_vertical_error_m
          [2] tangent_heading_error_rad
          [3] tangent_pitch_error_rad
          [4] progress_ratio
          [5] remaining_ratio
          [6] curvature_1_per_m
          [7] lookahead_heading_delta_rad
    """
    # Ensure batch dimension
    if attitude.ndim == 1:
        attitude = attitude.unsqueeze(0)
        squeeze_output = True
    else:
        squeeze_output = False

    batch_size = attitude.shape[0]
    tangent = projection.tangent_ned

    # Ensure tangent is batched
    if tangent.ndim == 1:
        tangent = tangent.unsqueeze(0).expand(batch_size, 3)

    # Compute tangent heading and pitch from tangent vector
    # tangent = [tx, ty, tz] in NED frame
    horizontal = torch.linalg.norm(tangent[:, :2], dim=1)
    tangent_heading = torch.atan2(tangent[:, 1], tangent[:, 0])  # atan2(ty, tx)
    tangent_pitch = torch.atan2(-tangent[:, 2], horizontal)      # atan2(-tz, sqrt(tx²+ty²))

    # Current attitude [roll, pitch, yaw]
    yaw = attitude[:, 2]
    pitch = attitude[:, 1]

    # Heading and pitch errors
    heading_error = wrap_angle(tangent_heading - yaw)
    pitch_error = wrap_angle(tangent_pitch - pitch)

    # Progress and remaining ratio
    total_length = path.total_length_m_for(batch_size)
    progress_ratio = torch.clamp(
        projection.progress_m / torch.clamp(total_length, min=NUMERICAL_EPSILON),
        0.0,
        1.0
    )
    remaining_ratio = 1.0 - progress_ratio

    # Lookahead
    lookahead_s = torch.clamp(
        projection.progress_m + lookahead_m,
        max=total_length
    )
    lookahead_point = path.point_at_s(lookahead_s)

    # Lookahead heading delta
    point_on_path = projection.point_ned_m
    if point_on_path.ndim == 1:
        point_on_path = point_on_path.unsqueeze(0).expand(batch_size, 3)

    delta = lookahead_point - point_on_path
    delta_horizontal = torch.linalg.norm(delta[:, :2], dim=1)

    lookahead_heading = torch.where(
        delta_horizontal > NUMERICAL_EPSILON,
        torch.atan2(delta[:, 1], delta[:, 0]),
        tangent_heading,
    )
    lookahead_delta = wrap_angle(lookahead_heading - tangent_heading)

    # Stack features (8D format)
    features = torch.stack([
        projection.horizontal_error_m if projection.horizontal_error_m.ndim > 0
            else projection.horizontal_error_m.expand(batch_size),
        projection.vertical_error_m if projection.vertical_error_m.ndim > 0
            else projection.vertical_error_m.expand(batch_size),
        heading_error,
        pitch_error,
        progress_ratio,
        remaining_ratio,
        projection.curvature_1_per_m if projection.curvature_1_per_m.ndim > 0
            else projection.curvature_1_per_m.expand(batch_size),
        lookahead_delta,
    ], dim=1)

    if squeeze_output:
        features = features.squeeze(0)

    return features


# Scenario-specific path factories

def get_s1_path(device: str = 'cpu') -> StraightLinePath:
    """Get S1 scenario path: straight line [0,0,-2] to [50,0,-2]."""
    return StraightLinePath(
        start_ned_m=(0.0, 0.0, -2.0),
        end_ned_m=(50.0, 0.0, -2.0),
        device=device,
    )


def get_held_out_path(device: str = 'cpu') -> StraightLinePath:
    """Get held-out scenario path: straight line at different depth."""
    return StraightLinePath(
        start_ned_m=(0.0, 0.0, -3.0),
        end_ned_m=(50.0, 0.0, -3.0),
        device=device,
    )


__all__ = [
    'PathProjection',
    'StraightLinePath',
    'wrap_angle',
    'build_pc_path_features',
    'get_s1_path',
    'get_held_out_path',
]
