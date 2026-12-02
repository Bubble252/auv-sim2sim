# Phase 2 策略加载实现方案

## 当前状态

**Checkpoint结构已验证**（alos_mod5_comp_final.pt）：
- Schema: `auv_odarrl_batch_checkpoint.v1`
- Observation schema: `pc_v1`
- Actor obs dim: 920
- Critic obs dim: 1128
- Policy kind: `pc_actor_critic`

**关键组件**：
- actor_encoder: 20→64维编码器
- path_encoder: 5维路径特征编码
- 观测归一化：empirical normalization（mean/var/std预训练）
- 输出：3维action (rudder, stern_plane, rpm)

## 技术复杂性评估

### 实现难度高

需要重建的完整流程：
1. 准备920维观测向量（state 12 + path 5 + command 3 + history等）
2. 应用empirical normalization（需要mean/var/std）
3. 通过actor_encoder编码
4. 通过path_encoder编码
5. 融合两个编码输出
6. MLP forward pass
7. 解码输出为控制指令

**参考实现**：
- `/data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-2b7a7e4/src/auv_lowlevel/cli/evaluate_pc_ppo/policy.py`
- `/data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-2b7a7e4/src/auv_lowlevel/batch/pc_policy.py`
- `/data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-2b7a7e4/src/auv_rl/ppo_policy.py`

### 现实的替代方案

#### 方案A: 继续Phase 1框架验证（推荐）
- **当前进度**：9/9 PASS（固定控制）
- **下一步**：用同样框架运行完整Phase 1（45 runs固定控制）
  - 5配置 × 3场景 × 3seeds
  - 预计16小时完成（每个run ~20秒）
  - 生成完整baseline数据
- **收益**：
  - 验证Stonefish框架长期稳定性
  - 生成对照数据用于后续分析
  - 为策略加载做完整测试环境

#### 方案B: 简化策略加载（后续任务）
- 只提取actor MLP（放弃path encoder）
- 用简化的观测向量（只用state 12维）
- 跳过empirical normalization
- 风险：策略性能下降，但可快速验证接入

#### 方案C: 借用OceanSim评估代码
- 检查是否有现成的PC ALOS评估器
- 适配到Stonefish IPC接口
- 最快但可能有环境差异

## 推荐执行计划

**立即执行（2小时）**：
1. 提交Phase 1框架完成文档 ✅
2. 创建Phase 1 Full Runs脚本（固定控制，所有45个组合）
3. 在服务器启动完整Phase 1 Grid评估

**并行进行（同时）**：
4. 研究OceanSim的PC ALOS评估代码
5. 或实现简化版策略加载（方案B）

**验收标准**：
- Phase 1 Full Grid: 45/45 PASS（固定控制）
- Phase 2 Single Config Test: ≥1个配置能成功加载策略
- 策略forward pass在GPU上<50ms

## 文件组织

```
scripts/
├── phase1_eval_grid.py          ✅ 完成 (9/9 PASS)
├── phase1_full_grid.py          📝 TODO: 45 runs版本
├── phase2_screen_grid.py        📝 TODO: 策略加载待实现
└── phase2_policy_loader.py      📝 TODO: PC ALOS加载器
```

## 下一步确认

用户决定：
- [ ] A: 继续完整Phase 1 (45 runs)，之后再做策略加载
- [ ] B: 立即尝试简化策略加载（可能失败）
- [ ] C: 寻找OceanSim代码复用机会

建议选择 **A**（最务实）。
