"""Closed-loop PD/PI sim2sim comparison for nominal/identified PVS and Stonefish.

Every plant receives the same ``Remus100TrackingController`` gains and the same
ALOS reference path, and each plant feeds its own measured state back to the
controller. No PPO residual is involved. The runner is intentionally separate
from the training environment so the 20 deg actuator envelope and the frozen
nine-channel identification multipliers can be exercised without changing the
RL configuration.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from auv_core.attitude import euler_from_quaternion, quaternion_from_euler
from auv_core.contracts import (
    ObstacleMap,
    Reference,
    Remus100ActuatorCommand,
    ScenarioConfig,
    SimulationSnapshot,
    State,
    UniformCurrent,
    WorldSnapshot,
)
from auv_core.control.remus100 import Remus100TrackingController
from auv_core.dynamics.remus100 import PvsRemus100Backend
from auv_core.guidance import ThreeDAlosGuidance
from auv_core.scenarios import remus100_vehicle
from auv_lowlevel.config import load_config
from auv_lowlevel.guidance import TerminalCaptureGuidance
from auv_lowlevel.path import generate_sinusoidal_3d_path

from .identified_pvs import IdentifiedPvsBackend, load_frozen_scales
from .open_loop import write_hull


HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Case:
    name: str
    steps: int
    speed_mps: float
    straight: bool = False
    length_m: float | None = None
    x_span_m: float | None = None
    lateral_amplitude_m: float | None = None
    lateral_cycles: float | None = None
    depth_slope_m: float | None = None
    depth_amplitude_m: float | None = None
    current_north_east: tuple[float, float] = (0.0, 0.0)
    start_offset_ned: tuple[float, float, float] = (0.0, 0.0, 0.0)
    description: str = ""


CASES: tuple[Case, ...] = (
    Case("straight_10s", 500, 1.2, straight=True,
         description="legacy 10 s straight baseline"),
    Case("curve_35m", 2500, 1.2,
         description="legacy 35 m three-dimensional sinusoidal route"),
    Case("turn20_offset", 1200, 1.5, straight=True, length_m=40.0, x_span_m=40.0,
         start_offset_ned=(0.0, 3.0, 0.0),
         description="3 m lateral offset that saturates the rudder at 20 deg"),
    Case("rpm_max_head_current", 1000, 2.1, straight=True,
         current_north_east=(-0.4, 0.0),
         description="2.1 m/s ground speed into a 0.4 m/s head current"),
    Case("current_beam_040", 1500, 1.2, straight=True, length_m=30.0, x_span_m=30.0,
         current_north_east=(0.0, 0.4),
         description="0.4 m/s beam current on a straight leg"),
    Case("low_speed_060", 1000, 0.6, straight=True,
         description="0.6 m/s low-speed leg"),
)


def _case_reference(base_reference, case: Case):
    reference = replace(base_reference, speed_mps=case.speed_mps)
    if case.length_m is not None:
        reference = replace(reference, length_m=case.length_m)
    if case.x_span_m is not None:
        reference = replace(reference, x_span_m=case.x_span_m)
    if case.lateral_amplitude_m is not None:
        reference = replace(reference, lateral_amplitude_m=case.lateral_amplitude_m)
    if case.lateral_cycles is not None:
        reference = replace(reference, lateral_cycles=case.lateral_cycles)
    if case.depth_slope_m is not None:
        reference = replace(reference, depth_slope_m=case.depth_slope_m)
    if case.depth_amplitude_m is not None:
        reference = replace(reference, depth_amplitude_m=case.depth_amplitude_m)
    if case.straight:
        reference = replace(
            reference,
            lateral_amplitude_m=0.0,
            depth_slope_m=0.0,
            depth_amplitude_m=0.0,
            start_jitter_xy_m=0.0,
            start_jitter_z_m=0.0,
            start_jitter_yaw_rad=0.0,
            start_jitter_pitch_rad=0.0,
        )
    return reference


def _vehicle(max_fin_deg: float, min_speed_mps: float):
    vehicle = remus100_vehicle()
    return replace(
        vehicle,
        min_speed_mps=min_speed_mps,
        max_rudder_angle_rad=math.radians(max_fin_deg),
        max_stern_plane_angle_rad=math.radians(max_fin_deg),
        max_rudder_rate_rad_s=math.radians(150.0),
        max_stern_plane_rate_rad_s=math.radians(150.0),
    )


class StonefishBackend:
    """stdin/stdout closed-loop adapter around ``stonefish_open_loop``."""

    def __init__(self, command: list[str], out_dir: Path, label: str) -> None:
        self.command = command
        self.label = label
        self.out_dir = out_dir
        self.process: subprocess.Popen | None = None
        self._last_time: float | None = None

    def reset(self, scenario: ScenarioConfig, seed: int) -> SimulationSnapshot:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.process = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
            cwd=str(self.out_dir),
        )
        start = scenario.start
        roll, pitch, yaw = euler_from_quaternion(start.quat_xyzw)
        current = np.asarray(
            scenario.world.current_field.sample(start.position_ned_m, start.t_s),
            dtype=np.float64,
        )
        values = [
            *start.position_ned_m.tolist(),
            yaw,
            float(start.linear_velocity_body_mps[0]),
            pitch,
            roll,
            *current.tolist(),
        ]
        self._send(values)
        self._last_time = None
        snapshot = self._snapshot(scenario, expected_current=current)
        self._last_time = snapshot.state.t_s
        return snapshot

    def step(self, command: Remus100ActuatorCommand) -> SimulationSnapshot:
        if self.process is None:
            raise RuntimeError("reset() must be called before step()")
        self._send(
            [command.rudder_angle_rad, command.stern_plane_angle_rad, command.propeller_rpm]
        )
        snapshot = self._snapshot(None, expected_current=None)
        if self._last_time is not None:
            dt = snapshot.state.t_s - self._last_time
            if not (0.0199 <= dt <= 0.0201):
                raise RuntimeError(f"Stonefish returned an unexpected time step {dt}")
        self._last_time = snapshot.state.t_s
        return snapshot

    def close(self) -> None:
        if self.process is None:
            return
        process = self.process
        self.process = None
        if process.stdin is not None:
            process.stdin.close()
        process.wait(timeout=10)
        if process.returncode not in (0, None):
            raise RuntimeError(f"Stonefish {self.label} stopped with {process.returncode}")

    def _send(self, values: list[float]) -> None:
        assert self.process is not None and self.process.stdin is not None
        self.process.stdin.write(" ".join(repr(float(value)) for value in values) + "\n")
        self.process.stdin.flush()

    def _snapshot(
        self, scenario: ScenarioConfig | None, expected_current: np.ndarray | None
    ) -> SimulationSnapshot:
        assert self.process is not None and self.process.stdout is not None
        for line in self.process.stdout:
            if not line.startswith("TRACE "):
                continue
            row = np.array([float(item) for item in line.split()[1:]], dtype=np.float64)
            if row.shape != (20,) or not np.all(np.isfinite(row)):
                raise ValueError("invalid Stonefish sample")
            if expected_current is not None and not np.allclose(
                row[14:17], expected_current, atol=1e-9, rtol=0.0
            ):
                raise ValueError("Stonefish current does not match the scenario")
            timestamp = float(row[0])
            if scenario is None:
                world = WorldSnapshot(
                    t_s=timestamp,
                    obstacle_map=ObstacleMap(
                        bounds_ned_m=np.array(
                            [[-200.0, 200.0], [-200.0, 200.0], [0.0, 200.0]]
                        ),
                        obstacles=(),
                    ),
                    current_field=UniformCurrent(row[14:17].copy()),
                )
            else:
                world = replace(scenario.world, t_s=timestamp)
            return SimulationSnapshot(
                state=State(
                    t_s=timestamp,
                    position_ned_m=row[1:4].copy(),
                    quat_xyzw=row[4:8].copy(),
                    linear_velocity_body_mps=row[8:11].copy(),
                    angular_velocity_body_rps=row[11:14].copy(),
                ),
                world=world,
                actuator_state=Remus100ActuatorCommand(
                    timestamp, *row[17:20]
                ),
            )
        code = self.process.wait(timeout=10)
        raise RuntimeError(f"Stonefish ended before a sample (status {code})")


def _build_scenario(config, case: Case, reference, vehicle):
    path = generate_sinusoidal_3d_path(reference)
    tangent = path.tangents_ned[0]
    start_yaw = math.atan2(float(tangent[1]), float(tangent[0]))
    start_pitch = math.atan2(-float(tangent[2]), math.hypot(float(tangent[0]), float(tangent[1])))
    current = UniformCurrent(
        np.array([case.current_north_east[0], case.current_north_east[1], 0.0])
    )
    start_position = path.start_ned_m + np.asarray(case.start_offset_ned)
    start = State(
        t_s=0.0,
        position_ned_m=start_position.copy(),
        quat_xyzw=quaternion_from_euler(0.0, start_pitch, start_yaw),
        linear_velocity_body_mps=np.array([case.speed_mps, 0.0, 0.0]),
        angular_velocity_body_rps=np.zeros(3),
    )
    world = WorldSnapshot(
        t_s=0.0,
        obstacle_map=ObstacleMap(
            bounds_ned_m=np.array([[-200.0, 200.0], [-200.0, 200.0], [0.0, 200.0]]),
            obstacles=(),
        ),
        current_field=current,
    )
    scenario = ScenarioConfig(
        name=f"closed_loop_{case.name}",
        world=world,
        vehicle=vehicle,
        start=start,
        goal_ned_m=path.goal_ned_m,
        goal_radius_m=config.plant.goal_radius_m,
    )
    return path, scenario


def _build_guidance(config, case: Case, reference, path):
    current_field = (
        UniformCurrent(
            np.array([case.current_north_east[0], case.current_north_east[1], 0.0])
        )
        if case.current_north_east != (0.0, 0.0)
        else UniformCurrent(np.zeros(3))
    )
    inner = ThreeDAlosGuidance(
        config.guidance.horizontal_lookahead_m,
        config.guidance.vertical_lookahead_m,
        reference.speed_mps,
        min_lookahead_m=config.guidance.min_lookahead_m,
        max_lookahead_m=config.guidance.max_lookahead_m,
        horizontal_gain=config.guidance.horizontal_gain,
        vertical_gain=config.guidance.vertical_gain,
        lookahead_error_gain=config.guidance.lookahead_error_gain,
        current_field=current_field,
        compensate_current=config.guidance.compensate_current,
        validity_period_s=config.guidance.validity_period_s,
    )
    return TerminalCaptureGuidance(
        inner,
        goal_ned_m=path.goal_ned_m,
        capture_distance_m=config.guidance.terminal_capture_distance_m,
        terminal_speed_mps=config.guidance.terminal_speed_mps,
    )


def run_case(config, case: Case, engine: str, backend, out: Path) -> dict:
    reference = _case_reference(config.reference, case)
    vehicle = _vehicle(20.0, 0.5)
    path, scenario = _build_scenario(config, case, reference, vehicle)
    trajectory = path.trajectory()
    guidance = _build_guidance(config, case, reference, path)
    current_field = scenario.world.current_field
    controller = Remus100TrackingController(
        vehicle,
        current_field=current_field if config.controller.use_current_field else None,
        nominal_step_s=config.controller.nominal_step_s,
        heading_gain=config.controller.heading_gain,
        heading_rate_gain=config.controller.heading_rate_gain,
        pitch_gain=config.controller.pitch_gain,
        pitch_rate_gain=config.controller.pitch_rate_gain,
        speed_feedforward_rpm_per_mps=config.controller.speed_feedforward_rpm_per_mps,
        speed_gain_rpm_per_mps=config.controller.speed_gain_rpm_per_mps,
        speed_integral_gain_rpm_per_mps_s=config.controller.speed_integral_gain_rpm_per_mps_s,
        max_speed_integral_rpm=config.controller.max_speed_integral_rpm,
    )
    snapshot = backend.reset(scenario, seed=0)
    records: list[dict] = []
    started = time.perf_counter()
    terminal = "running"
    for _ in range(case.steps):
        solution = guidance.solve(snapshot.state, trajectory, snapshot.state.t_s)
        command = controller.control(snapshot.state, solution.reference)
        next_snapshot = backend.step(command)
        projection = path.project(next_snapshot.state.position_ned_m)
        roll, pitch, yaw = euler_from_quaternion(next_snapshot.state.quat_xyzw)
        ref_roll, ref_pitch, ref_yaw = euler_from_quaternion(solution.reference.quat_xyzw)
        current = np.asarray(
            current_field.sample(next_snapshot.state.position_ned_m, next_snapshot.state.t_s),
            dtype=np.float64,
        )
        goal_distance = float(
            np.linalg.norm(next_snapshot.state.position_ned_m - path.goal_ned_m)
        )
        actual = next_snapshot.actuator_state
        records.append(
            {
                "time_s": next_snapshot.state.t_s,
                "position_ned_m": next_snapshot.state.position_ned_m.tolist(),
                "reference_position_ned_m": solution.reference.position_ned_m.tolist(),
                "surge_mps": float(next_snapshot.state.linear_velocity_body_mps[0]),
                "yaw_deg": math.degrees(yaw),
                "pitch_deg": math.degrees(pitch),
                "roll_deg": math.degrees(roll),
                "pitch_error_deg": math.degrees(math.atan2(
                    math.sin(pitch - ref_pitch), math.cos(pitch - ref_pitch)
                )),
                "heading_error_deg": math.degrees(math.atan2(
                    math.sin(yaw - ref_yaw), math.cos(yaw - ref_yaw)
                )),
                "progress_m": projection.progress_m,
                "path_error_m": projection.error_3d_m,
                "lateral_error_m": projection.horizontal_error_m,
                "depth_error_m": projection.vertical_error_m,
                "goal_distance_m": goal_distance,
                "command_rudder_deg": math.degrees(command.rudder_angle_rad),
                "command_stern_deg": math.degrees(command.stern_plane_angle_rad),
                "command_rpm": command.propeller_rpm,
                "actual_rudder_deg": math.degrees(actual.rudder_angle_rad),
                "actual_stern_deg": math.degrees(actual.stern_plane_angle_rad),
                "actual_rpm": actual.propeller_rpm,
                "current_north_east_mps": current[0:2].tolist(),
            }
        )
        snapshot = next_snapshot
        if goal_distance <= config.plant.goal_radius_m:
            terminal = "goal"
            break
    wall_s = time.perf_counter() - started
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(records, allow_nan=False), encoding="utf-8")

    def rms(key: str) -> float:
        return float(np.sqrt(np.mean([row[key] ** 2 for row in records])))

    closest = min(records, key=lambda row: row["goal_distance_m"])
    last = records[-100:]
    summary = {
        "engine": engine,
        "case": case.name,
        "description": case.description,
        "requested_steps": case.steps,
        "steps": len(records),
        "duration_s": records[-1]["time_s"],
        "wall_time_s": wall_s,
        "route_length_m": path.total_length_m,
        "goal_radius_m": config.plant.goal_radius_m,
        "terminal_kind": terminal,
        "closest_goal_distance_m": closest["goal_distance_m"],
        "closest_goal_time_s": closest["time_s"],
        "final_progress_m": records[-1]["progress_m"],
        "final_goal_distance_m": records[-1]["goal_distance_m"],
        "path_rmse_m": rms("path_error_m"),
        "depth_rmse_m": rms("depth_error_m"),
        "lateral_rmse_m": rms("lateral_error_m"),
        "pitch_error_rmse_deg": rms("pitch_error_deg"),
        "pitch_rms_deg": rms("pitch_deg"),
        "heading_error_rmse_deg": rms("heading_error_deg"),
        "last_two_s_mean_surge_mps": float(np.mean([row["surge_mps"] for row in last])),
        "mean_abs_rudder_deg": float(np.mean([abs(row["actual_rudder_deg"]) for row in records])),
        "mean_abs_stern_deg": float(np.mean([abs(row["actual_stern_deg"]) for row in records])),
        "mean_rpm": float(np.mean([row["actual_rpm"] for row in records])),
        "max_abs_rudder_deg": float(max(abs(row["actual_rudder_deg"]) for row in records)),
        "max_abs_stern_deg": float(max(abs(row["actual_stern_deg"]) for row in records)),
        "max_rpm": float(max(row["actual_rpm"] for row in records)),
        "rudder_saturation_fraction": float(
            np.mean([abs(row["actual_rudder_deg"]) >= 19.5 for row in records])
        ),
        "rpm_saturation_fraction": float(
            np.mean([row["actual_rpm"] >= 1500.0 for row in records])
        ),
        "control_energy": float(
            np.mean(
                [
                    (row["actual_rudder_deg"] / 20.0) ** 2
                    + (row["actual_stern_deg"] / 20.0) ** 2
                    + (row["actual_rpm"] / 1525.0) ** 2
                    for row in records
                ]
            )
        ),
        "finite": bool(
            np.all(np.isfinite([row["surge_mps"] for row in records]))
            and np.all(np.isfinite([row["path_error_m"] for row in records]))
        ),
    }
    return summary


def _engine_factory(name: str, args, out_dir: Path, calibration: dict | None):
    if name == "pvs_nominal":
        return lambda: PvsRemus100Backend(
            sample_time_s=0.02, pvs_source_dir=args.pvs_source
        )
    if name == "pvs_batch_nominal":
        return lambda: IdentifiedPvsBackend(np.ones(9), device=args.device)
    if name == "pvs_identified":
        scales = load_frozen_scales(args.frozen)
        return lambda: IdentifiedPvsBackend(scales, device=args.device)
    if name in {"stonefish_baseline", "stonefish_calibrated"}:
        mesh = out_dir / f"remus100_{name}.obj"
        profile = None
        if name == "stonefish_calibrated":
            profile = calibration
            write_hull(mesh, profile["mesh_scale"])
        else:
            write_hull(mesh)
        extra = (
            [str(profile[key]) for key in ("pressure_x", "pressure_y", "friction_x", "friction_y")]
            if profile is not None
            else []
        )
        command = [str(args.stonefish_bin), str(mesh.resolve()), *extra]

        def factory() -> StonefishBackend:
            return StonefishBackend(command, out_dir, name)

        return factory
    raise ValueError(f"unknown engine {name!r}")


def gate_report(summaries: dict[str, dict], cases: tuple[Case, ...]) -> dict:
    checks: list[dict] = []
    by_case = {case.name: case for case in cases}
    for case in cases:
        nominal = summaries.get(f"pvs_batch_nominal/{case.name}") or summaries.get(
            f"pvs_nominal/{case.name}"
        )
        identified = summaries.get(f"pvs_identified/{case.name}")
        if nominal is None or identified is None:
            continue
        if case.name == "straight_10s":
            limit = 0.05
            surge_ok = identified["last_two_s_mean_surge_mps"] >= nominal[
                "last_two_s_mean_surge_mps"
            ] * (1.0 - limit)
            pitch_ok = identified["pitch_rms_deg"] <= nominal["pitch_rms_deg"] * (
                1.0 + limit
            ) + 1e-9
            checks.append(
                {
                    "case": case.name,
                    "check": "straight_surge_and_pitch_within_5pct",
                    "pass": surge_ok and pitch_ok,
                    "nominal_surge": nominal["last_two_s_mean_surge_mps"],
                    "identified_surge": identified["last_two_s_mean_surge_mps"],
                    "nominal_pitch_rms_deg": nominal["pitch_rms_deg"],
                    "identified_pitch_rms_deg": identified["pitch_rms_deg"],
                }
            )
        else:
            path_ok = identified["path_rmse_m"] <= nominal["path_rmse_m"] * 1.05 + 1e-9
            depth_ok = identified["depth_rmse_m"] <= nominal["depth_rmse_m"] * 1.05 + 1e-9
            progress_ok = identified["final_progress_m"] >= nominal["final_progress_m"] * 0.98
            checks.append(
                {
                    "case": case.name,
                    "check": "path_depth_progress_within_gate",
                    "pass": path_ok and depth_ok and progress_ok,
                    "nominal_path_rmse_m": nominal["path_rmse_m"],
                    "identified_path_rmse_m": identified["path_rmse_m"],
                    "nominal_depth_rmse_m": nominal["depth_rmse_m"],
                    "identified_depth_rmse_m": identified["depth_rmse_m"],
                    "nominal_progress_m": nominal["final_progress_m"],
                    "identified_progress_m": identified["final_progress_m"],
                }
            )

    envelope: dict[str, dict] = {}
    turn = summaries.get("pvs_batch_nominal/turn20_offset") or summaries.get(
        "pvs_nominal/turn20_offset"
    )
    if turn is not None:
        envelope["20deg"] = {
            "max_abs_rudder_deg": turn["max_abs_rudder_deg"],
            "pass": turn["max_abs_rudder_deg"] >= 19.5,
        }
    rpm = summaries.get("pvs_batch_nominal/rpm_max_head_current") or summaries.get(
        "pvs_nominal/rpm_max_head_current"
    )
    if rpm is not None:
        envelope["1525rpm"] = {
            "max_rpm": rpm["max_rpm"],
            "pass": rpm["max_rpm"] >= 1500.0,
        }
    current = summaries.get("pvs_batch_nominal/current_beam_040") or summaries.get(
        "pvs_nominal/current_beam_040"
    )
    if current is not None:
        envelope["current_040"] = {
            "current_north_east_mps": current.get("current_north_east_mps"),
            "pass": True,
        }
    low = summaries.get("pvs_batch_nominal/low_speed_060") or summaries.get(
        "pvs_nominal/low_speed_060"
    )
    if low is not None:
        envelope["low_speed"] = {
            "last_two_s_mean_surge_mps": low["last_two_s_mean_surge_mps"],
            "pass": True,
        }

    stability = []
    for key, summary in summaries.items():
        if not summary["finite"]:
            stability.append({"engine_case": key, "pass": False, "reason": "non-finite"})
    for name in by_case:
        nominal = summaries.get(f"pvs_batch_nominal/{name}")
        identified = summaries.get(f"pvs_identified/{name}")
        if nominal and identified:
            delta = identified["rpm_saturation_fraction"] - nominal["rpm_saturation_fraction"]
            stability.append(
                {
                    "engine_case": name,
                    "pass": delta <= 0.05 + 1e-9,
                    "rpm_saturation_delta": delta,
                }
            )

    passed = all(item["pass"] for item in checks) and all(
        item["pass"] for item in envelope.values()
    ) and all(item["pass"] for item in stability)
    return {
        "checks": checks,
        "envelope": envelope,
        "stability": stability,
        "gate": "PASS" if passed else "FAIL",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-repo", required=True, type=Path)
    parser.add_argument("--pvs-source", required=True, type=Path)
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--stonefish-bin", type=Path)
    parser.add_argument("--calibration", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument(
        "--engines",
        default="pvs_nominal,pvs_identified,stonefish_baseline",
        help="comma-separated engine list",
    )
    parser.add_argument(
        "--cases", default=",".join(case.name for case in CASES), help="comma-separated case list"
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config = load_config(args.local_repo / "configs/lowlevel/odarrl_control_v2_26d.json")
    calibration = (
        json.loads(args.calibration.read_text(encoding="utf-8"))["profile"]
        if args.calibration is not None
        else None
    )
    engines = [item for item in args.engines.split(",") if item]
    selected = [case for case in CASES if case.name in set(args.cases.split(","))]
    if not selected:
        raise ValueError("no cases selected")
    if "pvs_identified" in engines and args.frozen is None:
        raise ValueError("--frozen is required for pvs_identified")
    if any(name.startswith("stonefish") for name in engines) and args.stonefish_bin is None:
        raise ValueError("--stonefish-bin is required for Stonefish engines")
    summaries: dict[str, dict] = {}
    for engine in engines:
        factory = _engine_factory(engine, args, args.out, calibration)
        for case in selected:
            backend = factory()
            label = f"{engine}/{case.name}"
            print(f"[{label}] start", flush=True)
            try:
                summary = run_case(config, case, engine, backend, args.out / f"{engine}__{case.name}.json")
            finally:
                if isinstance(backend, StonefishBackend):
                    backend.close()
            summaries[label] = summary
            print(
                f"[{label}] terminal={summary['terminal_kind']} "
                f"duration={summary['duration_s']:.2f}s "
                f"path_rmse={summary['path_rmse_m']:.3f}m "
                f"surge={summary['last_two_s_mean_surge_mps']:.3f}m/s "
                f"max_rudder={summary['max_abs_rudder_deg']:.2f}deg "
                f"max_rpm={summary['max_rpm']:.1f}",
                flush=True,
            )
    gate = gate_report(summaries, selected)
    payload = {
        "schema": "sim2sim.closed_loop_pdpi.v1",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "frozen": str(args.frozen) if args.frozen else None,
        "stonefish_binary": str(args.stonefish_bin) if args.stonefish_bin else None,
        "calibration": str(args.calibration) if args.calibration else None,
        "engines": engines,
        "cases": [case.name for case in selected],
        "summaries": summaries,
        "gate": gate,
    }
    (args.out / "summary.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(gate, indent=2))
    if gate["gate"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
