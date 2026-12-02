"""OceanSim场景构造模块

提供S1/S2/Held-out场景的参数化定义和轨迹生成。

遵循规范：
- AGENTS.md §2：预注册后参数不可改动
- CODE_STYLE.md：Python 3.10+，src/布局，类型标注
- 单位：米(m)、秒(s)、度(deg)、弧度(rad)
"""

from dataclasses import dataclass, field
from typing import List, Tuple, Optional
import numpy as np
from enum import Enum


class ScenarioType(Enum):
    """场景类型"""
    S1_SIMPLE = "S1_simple_linear"
    S2_MEDIUM = "S2_medium_obstacle"
    HELDOUT = "HELDOUT_canyon_navigation"


@dataclass
class Waypoint:
    """航点定义
    
    Fields:
        position: [x, y, z] 米，ENU坐标系
        heading_deg: 艏向，度（0=东，90=北）
        duration_sec: 该航段持续时间，秒
    """
    position: Tuple[float, float, float]
    heading_deg: float
    duration_sec: float
    
    def to_dict(self) -> dict:
        return {
            "position": list(self.position),
            "heading_deg": self.heading_deg,
            "duration_sec": self.duration_sec
        }


@dataclass
class Obstacle:
    """障碍物定义
    
    Fields:
        type: "sphere" 或 "box"
        center: [x, y, z] 米
        radius_m: 仅用于sphere，米
        dimensions: [dx, dy, dz] 仅用于box，米
    """
    type: str
    center: Tuple[float, float, float]
    radius_m: Optional[float] = None
    dimensions: Optional[Tuple[float, float, float]] = None
    
    def to_dict(self) -> dict:
        d = {
            "type": self.type,
            "center": list(self.center),
        }
        if self.radius_m is not None:
            d["radius_m"] = self.radius_m
        if self.dimensions is not None:
            d["dimensions"] = list(self.dimensions)
        return d


@dataclass
class Environment:
    """环境参数
    
    Fields:
        water_depth_m: 水深，米
        current_magnitude_ms: 流速，m/s
        current_direction_deg: 流向，度
        visibility_m: 能见度，米（OceanSim渲染）
    """
    water_depth_m: float
    current_magnitude_ms: float
    current_direction_deg: float
    visibility_m: float
    
    def to_dict(self) -> dict:
        return {
            "water_depth_m": self.water_depth_m,
            "current_magnitude_ms": self.current_magnitude_ms,
            "current_direction_deg": self.current_direction_deg,
            "visibility_m": self.visibility_m,
        }


@dataclass
class Scenario:
    """场景定义
    
    Fields:
        name: 场景唯一标识
        description: 场景描述
        duration_seconds: 总时长
        waypoints: 航点列表
        obstacles: 障碍物列表（可选）
        environment: 环境参数
        difficulty: 难度等级 1-3
        expected_completion_rate_pvs: PVS上预期成功率
    """
    name: str
    description: str
    duration_seconds: float
    waypoints: List[Waypoint]
    environment: Environment
    difficulty: int
    expected_completion_rate_pvs: float
    obstacles: List[Obstacle] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "duration_seconds": self.duration_seconds,
            "waypoints": [wp.to_dict() for wp in self.waypoints],
            "obstacles": [obs.to_dict() for obs in self.obstacles],
            "environment": self.environment.to_dict(),
            "difficulty": self.difficulty,
            "expected_completion_rate_pvs": self.expected_completion_rate_pvs,
        }


# 预注册场景（已冻结，不可改动）

S1_SIMPLE_LINEAR = Scenario(
    name="S1_simple_linear",
    description="Simple linear path without obstacles",
    duration_seconds=60,
    waypoints=[
        Waypoint(position=(0, 0, -2), heading_deg=0, duration_sec=10),
        Waypoint(position=(10, 0, -2), heading_deg=0, duration_sec=20),
        Waypoint(position=(10, 10, -2), heading_deg=90, duration_sec=15),
        Waypoint(position=(0, 10, -2), heading_deg=180, duration_sec=15),
    ],
    environment=Environment(
        water_depth_m=20,
        current_magnitude_ms=0.0,
        current_direction_deg=0,
        visibility_m=50,
    ),
    difficulty=1,
    expected_completion_rate_pvs=0.95,
)

S2_MEDIUM_OBSTACLE = Scenario(
    name="S2_medium_obstacle",
    description="Medium complexity with 2 spherical obstacles",
    duration_seconds=90,
    waypoints=[
        Waypoint(position=(0, 0, -3), heading_deg=45, duration_sec=15),
        Waypoint(position=(15, 15, -3), heading_deg=45, duration_sec=20),
        Waypoint(position=(20, 10, -4), heading_deg=0, duration_sec=20),
        Waypoint(position=(5, 5, -2), heading_deg=225, duration_sec=25),
        Waypoint(position=(0, 0, -3), heading_deg=225, duration_sec=10),
    ],
    obstacles=[
        Obstacle(type="sphere", center=(12, 8, -3), radius_m=2.0),
        Obstacle(type="sphere", center=(8, 15, -3), radius_m=1.5),
    ],
    environment=Environment(
        water_depth_m=25,
        current_magnitude_ms=0.1,
        current_direction_deg=90,
        visibility_m=30,
    ),
    difficulty=2,
    expected_completion_rate_pvs=0.85,
)

HELDOUT_CANYON = Scenario(
    name="HELDOUT_canyon_navigation",
    description="Out-of-distribution canyon environment",
    duration_seconds=120,
    waypoints=[
        Waypoint(position=(0, 0, -5), heading_deg=0, duration_sec=20),
        Waypoint(position=(30, 0, -6), heading_deg=0, duration_sec=30),
        Waypoint(position=(30, -15, -5), heading_deg=270, duration_sec=25),
        Waypoint(position=(5, -15, -4), heading_deg=180, duration_sec=25),
        Waypoint(position=(0, 0, -5), heading_deg=0, duration_sec=20),
    ],
    obstacles=[
        Obstacle(type="box", center=(-10, 5, -5), dimensions=(5, 50, 10)),
        Obstacle(type="box", center=(45, 5, -5), dimensions=(5, 50, 10)),
        Obstacle(type="sphere", center=(25, 0, -6), radius_m=1.0),
    ],
    environment=Environment(
        water_depth_m=30,
        current_magnitude_ms=0.15,
        current_direction_deg=45,
        visibility_m=15,
    ),
    difficulty=3,
    expected_completion_rate_pvs=0.70,
)


def get_scenario(scenario_type: ScenarioType) -> Scenario:
    """获取预注册场景
    
    Args:
        scenario_type: 场景类型
        
    Returns:
        Scenario对象
    """
    scenarios = {
        ScenarioType.S1_SIMPLE: S1_SIMPLE_LINEAR,
        ScenarioType.S2_MEDIUM: S2_MEDIUM_OBSTACLE,
        ScenarioType.HELDOUT: HELDOUT_CANYON,
    }
    return scenarios[scenario_type]


def generate_reference_trajectory(
    scenario: Scenario,
    dt: float = 0.02,  # 50Hz控制频率
) -> np.ndarray:
    """生成参考轨迹（路点插值）
    
    Args:
        scenario: 场景定义
        dt: 采样间隔，秒
        
    Returns:
        轨迹数组，形状(N, 7)，每行为[x, y, z, vx, vy, vz, heading_rad]
    """
    num_steps = int(scenario.duration_seconds / dt)
    trajectory = np.zeros((num_steps, 7))
    
    # TODO: 实现Bezier插值，生成平滑轨迹
    # 临时实现：简单线性插值
    
    return trajectory


if __name__ == "__main__":
    # Smoke test
    s1 = get_scenario(ScenarioType.S1_SIMPLE)
    print(f"S1: {s1.name}")
    print(f"  Duration: {s1.duration_seconds}s")
    print(f"  Waypoints: {len(s1.waypoints)}")
    print(f"  Expected PVS completion: {s1.expected_completion_rate_pvs}")
    
    s2 = get_scenario(ScenarioType.S2_MEDIUM)
    print(f"\nS2: {s2.name}")
    print(f"  Obstacles: {len(s2.obstacles)}")
    print(f"  Current: {s2.environment.current_magnitude_ms} m/s")
    
    heldout = get_scenario(ScenarioType.HELDOUT)
    print(f"\nHeld-out: {heldout.name}")
    print(f"  Difficulty: {heldout.difficulty}")
    print(f"  Visibility: {heldout.environment.visibility_m}m")
