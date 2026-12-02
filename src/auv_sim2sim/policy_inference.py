"""Policy inference module for BC + PPO frozen residual architecture."""

import torch
from pathlib import Path
from typing import Dict, Tuple, Optional
from .observation_correct import GroupNormalizer


class BCPPOPolicy:
    """Frozen BC + PPO residual policy inference."""
    
    def __init__(self, checkpoint_path: str, device: str = 'cpu'):
        """Load BC and PPO networks from checkpoint.
        
        Args:
            checkpoint_path: Path to .pt checkpoint
            device: torch device ('cpu' or 'cuda')
        """
        self.device = device
        checkpoint = torch.load(checkpoint_path, map_location=device)
        model_state = checkpoint['model_state_dict']
        
        # Load normalization statistics if available
        # Checkpoint stores 20-dim stats: state(12) + path(5) + command(3)
        self.normalizer: Optional[GroupNormalizer] = None
        if '_ppo_actor_normalizer._mean' in model_state:
            mean_20d = model_state['_ppo_actor_normalizer._mean'][0]  # (20,)
            std_20d = model_state['_ppo_actor_normalizer._std'][0]    # (20,)
            
            # Split into groups: state(12) + path(5) + command(3) = 20
            state_mean = mean_20d[:12]
            state_std = std_20d[:12]
            
            path_mean = mean_20d[12:17]
            path_std = std_20d[12:17]
            
            command_mean = mean_20d[17:20]
            command_std = std_20d[17:20]
            
            self.normalizer = GroupNormalizer(
                norm_state_mean=state_mean,
                norm_state_std=state_std,
                norm_path_mean=path_mean,
                norm_path_std=path_std,
                norm_command_mean=command_mean,
                norm_command_std=command_std,
                device=device
            )
        
        # Build BC networks
        self.bc_actor = self._build_actor(model_state, 'frozen_bc_actor.')
        self.bc_encoder = self._build_encoder(model_state, 'frozen_bc_actor_encoder.network.')
        self.bc_path_encoder = self._build_path_encoder(model_state, 'frozen_bc_path_encoder.')
        
        # Build PPO networks
        self.ppo_actor = self._build_actor(model_state, 'actor.')
        self.ppo_encoder = self._build_encoder(model_state, 'actor_encoder.network.')
        self.ppo_path_encoder = self._build_path_encoder(model_state, 'path_encoder.')
        
        # Set to eval mode
        for net in [self.bc_actor, self.bc_encoder, self.bc_path_encoder,
                    self.ppo_actor, self.ppo_encoder, self.ppo_path_encoder]:
            net.eval()
    
    def _build_actor(self, state_dict: Dict, prefix: str) -> torch.nn.Module:
        """Build actor MLP: 131 -> 512 -> 256 -> 128 -> 3."""
        actor = torch.nn.Sequential(
            torch.nn.Linear(131, 512),
            torch.nn.ELU(),
            torch.nn.Linear(512, 256),
            torch.nn.ELU(),
            torch.nn.Linear(256, 128),
            torch.nn.ELU(),
            torch.nn.Linear(128, 3),
        )
        weights = {k.replace(prefix, ''): v for k, v in state_dict.items() if k.startswith(prefix)}
        actor.load_state_dict(weights)
        return actor.to(self.device)
    
    def _build_encoder(self, state_dict: Dict, prefix: str) -> torch.nn.Module:
        """Build state encoder: 20 -> 128 -> 128 -> 60."""
        encoder = torch.nn.Sequential(
            torch.nn.Linear(20, 128),
            torch.nn.ELU(),
            torch.nn.Linear(128, 128),
            torch.nn.ELU(),
            torch.nn.Linear(128, 60),
        )
        weights = {k.replace(prefix, ''): v for k, v in state_dict.items() if k.startswith(prefix)}
        encoder.load_state_dict(weights)
        return encoder.to(self.device)
    
    def _build_path_encoder(self, state_dict: Dict, prefix: str) -> torch.nn.Module:
        """Build path encoder: 5 -> 64 -> 64."""
        encoder = torch.nn.Sequential(
            torch.nn.Linear(5, 64),
            torch.nn.ELU(),
            torch.nn.Linear(64, 64),
        )
        weights = {k.replace(prefix, ''): v for k, v in state_dict.items() if k.startswith(prefix)}
        encoder.load_state_dict(weights)
        return encoder.to(self.device)
    
    def _encode(self, state_20d: torch.Tensor, path_5d: torch.Tensor, command_3d: torch.Tensor,
                encoder: torch.nn.Module, path_encoder: torch.nn.Module) -> torch.Tensor:
        """Encode observations into 131-dim actor input.
        
        Args:
            state_20d: (20,) state vector
            path_5d: (5,) path features
            command_3d: (3,) target command
            encoder: state encoder network
            path_encoder: path encoder network
            
        Returns:
            (131,) encoded input for actor
        """
        z_state = encoder(state_20d.unsqueeze(0)).squeeze(0)  # (60,)
        c_path = path_encoder(path_5d.unsqueeze(0)).squeeze(0)  # (64,)
        
        # Fuse: [z_state(60), command(3), c_path(64), padding(4)] = 131
        actor_input = torch.cat([
            z_state,            # 60
            command_3d,         # 3
            c_path,             # 64
            torch.zeros(4, device=self.device),  # 4 padding
        ], dim=0)
        
        return actor_input
    
    def infer(self, state_20d: torch.Tensor, path_5d: torch.Tensor, command_3d: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """Run BC + PPO inference.
        
        Args:
            state_20d: (20,) state vector [pos(3), att(3), ang_rate(3), vel(3), 
                       target_cmd(3), cmd_error(3), progress(2)]
            path_5d: (5,) path features [h_error, v_error, heading_error, pitch_error, progress]
            command_3d: (3,) target command [heading, pitch, speed]
            
        Returns:
            bc_action: (3,) BC base action
            ppo_residual: (3,) PPO residual
            final_action: (3,) BC + PPO
        """
        # Ensure correct device and dtype
        state_20d = state_20d.to(self.device, dtype=torch.float32)
        path_5d = path_5d.to(self.device, dtype=torch.float32)
        command_3d = command_3d.to(self.device, dtype=torch.float32)
        
        with torch.no_grad():
            # BC inference
            bc_input = self._encode(state_20d, path_5d, command_3d, 
                                   self.bc_encoder, self.bc_path_encoder)
            bc_action = self.bc_actor(bc_input.unsqueeze(0)).squeeze(0)
            
            # PPO inference
            ppo_input = self._encode(state_20d, path_5d, command_3d,
                                    self.ppo_encoder, self.ppo_path_encoder)
            ppo_residual = self.ppo_actor(ppo_input.unsqueeze(0)).squeeze(0)
            
            # Final action
            final_action = bc_action + ppo_residual
        
        return bc_action, ppo_residual, final_action
    
    def infer_final(self, state_20d: torch.Tensor, path_5d: torch.Tensor, command_3d: torch.Tensor) -> torch.Tensor:
        """Run inference and return only final action.
        
        Args:
            state_20d: (20,) state vector
            path_5d: (5,) path features
            command_3d: (3,) target command
            
        Returns:
            final_action: (3,) BC + PPO action
        """
        _, _, final_action = self.infer(state_20d, path_5d, command_3d)
        return final_action


__all__ = ['BCPPOPolicy']
