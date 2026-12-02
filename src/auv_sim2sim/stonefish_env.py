"""Stonefish simulator environment wrapper."""

import subprocess
import os
from typing import Tuple, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class StonefishState:
    """Stonefish state at one timestep."""
    t: float
    position: Tuple[float, float, float]  # x, y, z
    attitude: Tuple[float, float, float]  # roll, pitch, yaw
    velocity: Tuple[float, float, float]  # u, v, w
    angular_rate: Tuple[float, float, float]  # p, q, r


class StonefishEnv:
    """Wrapper for Stonefish C++ simulator."""
    
    # Scenario configurations
    SCENARIOS = {
        'S1': {
            'init': [0.0, 0.0, -2.0, 0.0, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0],
            'duration_s': 60.0,
            'path_length': 50.0,
            'description': 'Simple straight-line, 60 seconds',
        },
        'S2': {
            'init': [0.0, 0.0, -2.0, 0.0, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0],
            'duration_s': 90.0,
            'path_length': 70.0,
            'description': 'Longer trajectory, 90 seconds',
        },
        'held_out': {
            'init': [0.0, 0.0, -3.0, 0.0, 1.5, 0.0, 0.0, 0.0, 0.0, 0.0],
            'duration_s': 60.0,
            'path_length': 50.0,
            'description': 'Held-out scenario, different depth',
        },
    }
    
    def __init__(self, 
                 stonefish_bin: str,
                 mesh_file: str,
                 scenario: str = 'S1',
                 dt: float = 0.02):
        """Initialize Stonefish environment.
        
        Args:
            stonefish_bin: Path to Stonefish executable
            mesh_file: Path to mesh file
            scenario: Scenario name ('S1', 'S2', 'held_out')
            dt: Simulation timestep in seconds
        """
        self.stonefish_bin = stonefish_bin
        self.mesh_file = mesh_file
        self.dt = dt
        
        if scenario not in self.SCENARIOS:
            raise ValueError(f"Unknown scenario: {scenario}. Available: {list(self.SCENARIOS.keys())}")
        
        self.scenario = scenario
        self.scenario_config = self.SCENARIOS[scenario]
        self.max_steps = int(self.scenario_config['duration_s'] / dt)
        self.path_length = self.scenario_config['path_length']
        
        self.process: Optional[subprocess.Popen] = None
        self.step_count = 0
    
    def reset(self) -> StonefishState:
        """Start Stonefish and initialize scenario.
        
        Returns:
            Initial state
        """
        # Terminate existing process
        if self.process is not None:
            self.close()
        
        # Start Stonefish
        self.process = subprocess.Popen(
            [self.stonefish_bin, self.mesh_file],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
        )
        
        # Send initialization command
        init_params = self.scenario_config['init']
        init_line = ' '.join(str(x) for x in init_params) + '\n'
        self.process.stdin.write(init_line)
        self.process.stdin.flush()
        
        # Read initial TRACE
        for _ in range(50):
            line = self.process.stdout.readline()
            if line.startswith("TRACE"):
                state = self._parse_trace(line)
                self.step_count = 0
                return state
        
        raise RuntimeError("Failed to get initial TRACE from Stonefish")
    
    def step(self, action: Tuple[float, float, float]) -> Tuple[StonefishState, bool]:
        """Execute one step.
        
        Args:
            action: (heading_rpm, pitch_rpm, thrust_rpm)
            
        Returns:
            state: Next state
            done: Episode finished
        """
        if self.process is None:
            raise RuntimeError("Environment not initialized. Call reset() first.")
        
        # Send action
        heading_rpm, pitch_rpm, thrust_rpm = action
        cmd = f"{heading_rpm} {pitch_rpm} {thrust_rpm}\n"
        self.process.stdin.write(cmd)
        self.process.stdin.flush()
        
        # Read TRACE
        for _ in range(10):
            line = self.process.stdout.readline()
            if line.startswith("TRACE"):
                state = self._parse_trace(line)
                self.step_count += 1
                done = self.step_count >= self.max_steps
                return state, done
        
        raise RuntimeError("Failed to get TRACE from Stonefish")
    
    def _parse_trace(self, line: str) -> StonefishState:
        """Parse TRACE line into structured state.
        
        Args:
            line: TRACE line from Stonefish
            
        Returns:
            Parsed state
        """
        fields = line.split()
        if len(fields) < 14:
            raise ValueError(f"Invalid TRACE line: {line}")
        
        return StonefishState(
            t=float(fields[1]),
            position=(float(fields[2]), float(fields[3]), float(fields[4])),
            attitude=(float(fields[5]), float(fields[6]), float(fields[7])),
            velocity=(float(fields[8]), float(fields[9]), float(fields[10])),
            angular_rate=(float(fields[11]), float(fields[12]), float(fields[13])),
        )
    
    def close(self):
        """Close Stonefish process."""
        if self.process is not None:
            try:
                self.process.stdin.close()
                self.process.terminate()
                self.process.wait(timeout=5)
            except Exception:
                self.process.kill()
            finally:
                self.process = None
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
    
    def get_scenario_info(self) -> Dict[str, Any]:
        """Get current scenario configuration.
        
        Returns:
            Scenario info dict
        """
        return {
            'scenario': self.scenario,
            'duration_s': self.scenario_config['duration_s'],
            'max_steps': self.max_steps,
            'path_length': self.path_length,
            'dt': self.dt,
            'description': self.scenario_config['description'],
        }


__all__ = ['StonefishEnv', 'StonefishState']
