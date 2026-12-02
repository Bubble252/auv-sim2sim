"""Single episode evaluator."""

import json
import math
from pathlib import Path
from typing import Dict, Any, List
from dataclasses import dataclass, asdict

from .stonefish_env import StonefishEnv, StonefishState
from .observation import ObservationBuilder
from .policy_inference import BCPPOPolicy


@dataclass
class EpisodeResult:
    """Result of one episode evaluation."""
    # Metadata
    config: str
    scenario: str
    seed: int
    
    # Completion
    status: str  # 'completed', 'timeout', 'crashed'
    steps: int
    duration_s: float
    
    # Performance
    final_x: float
    final_y: float
    final_z: float
    distance_traveled: float
    avg_speed_mps: float
    
    # Success metrics
    success: bool
    timeout: bool
    crashed: bool
    
    # Additional info
    max_x: float
    min_z: float
    max_z: float


def evaluate_episode(
    env: StonefishEnv,
    policy: BCPPOPolicy,
    obs_builder: ObservationBuilder,
    config_name: str,
    seed: int,
    save_trace: bool = False,
    trace_path: Path = None,
) -> EpisodeResult:
    """Evaluate one episode.
    
    Args:
        env: Stonefish environment
        policy: BC + PPO policy (with normalization)
        obs_builder: Observation builder (with normalization)
        config_name: Configuration name
        seed: Seed for this run
        save_trace: Whether to save step-by-step trace
        trace_path: Path to save trace (if save_trace=True)
        
    Returns:
        Episode result
    """
    # Reset environment
    state = env.reset()
    
    # Tracking
    positions_x: List[float] = [state.position[0]]
    positions_z: List[float] = [state.position[2]]
    
    trace = []
    if save_trace:
        trace.append({
            'step': 0,
            't': state.t,
            'position': list(state.position),
            'attitude': list(state.attitude),
            'velocity': list(state.velocity),
        })
    
    # Run episode
    done = False
    crashed = False
    step = 0
    
    while not done:
        try:
            # Build observation
            state_20d, path_5d, command_3d = obs_builder.build_observation(
                position=state.position,
                attitude=state.attitude,
                angular_rate=state.angular_rate,
                velocity=state.velocity,
                target_heading=0.0,
                target_pitch=0.0,
                target_speed=1.5,
                path_length=env.path_length,
            )
            
            # Policy inference
            action = policy.infer_final(state_20d, path_5d, command_3d)
            action_tuple = (action[0].item(), action[1].item(), action[2].item())
            
            # Step environment
            state, done = env.step(action_tuple)
            step += 1
            
            # Track positions
            positions_x.append(state.position[0])
            positions_z.append(state.position[2])
            
            if save_trace:
                trace.append({
                    'step': step,
                    't': state.t,
                    'position': list(state.position),
                    'attitude': list(state.attitude),
                    'velocity': list(state.velocity),
                    'action': list(action_tuple),
                })
        
        except Exception as e:
            print(f"  ❌ Episode crashed at step {step}: {e}")
            crashed = True
            break
    
    # Save trace
    if save_trace and trace_path is not None:
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        with open(trace_path, 'w') as f:
            json.dump(trace, f, indent=2)
    
    # Compute metrics
    final_x, final_y, final_z = state.position
    distance_traveled = final_x - positions_x[0]  # Simple X distance
    duration_s = state.t
    avg_speed_mps = distance_traveled / duration_s if duration_s > 0 else 0.0
    
    max_x = max(positions_x)
    min_z = min(positions_z)
    max_z = max(positions_z)
    
    # Determine status and success
    timeout = done and not crashed
    
    if crashed:
        status = 'crashed'
        success = False
    elif timeout:
        status = 'timeout'
        # Success if reached reasonable distance (e.g., >10m for S1)
        success = distance_traveled > 10.0
    else:
        status = 'completed'
        success = distance_traveled > 10.0
    
    return EpisodeResult(
        config=config_name,
        scenario=env.scenario,
        seed=seed,
        status=status,
        steps=step,
        duration_s=duration_s,
        final_x=final_x,
        final_y=final_y,
        final_z=final_z,
        distance_traveled=distance_traveled,
        avg_speed_mps=avg_speed_mps,
        success=success,
        timeout=timeout,
        crashed=crashed,
        max_x=max_x,
        min_z=min_z,
        max_z=max_z,
    )


def save_summary(result: EpisodeResult, output_path: Path):
    """Save episode summary to JSON.
    
    Args:
        result: Episode result
        output_path: Path to save summary.json
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(asdict(result), f, indent=2)


__all__ = ['EpisodeResult', 'evaluate_episode', 'save_summary']
