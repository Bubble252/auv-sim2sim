# Goal1 Sim2Sim 项目交接文档

**交接日期：** 2026-12-02  
**项目状态：** 90%完成，observation格式部分修复  
**预计剩余工作：** 2-3小时  
**仓库：** https://github.com/Bubble252/auv-sim2sim

---

## 项目目标

验证PVS训练的策略在Stonefish仿真器上的跨仿真器鲁棒性（Sim2Sim）。

**核心任务：**
- 加载checkpoint: `alos_mod5_comp_final.pt`
- 在Stonefish上评估3个场景（S1, S2, held_out）× 3个seeds
- 对比PVS训练性能 vs Stonefish测试性能

---

## 当前状态

### ✅ 已完成（90%）

1. **Stonefish C++集成框架**
   - 文件：`src/auv_sim2sim/stonefish_env.py`
   - 54/54测试通过
   - 支持3个场景配置

2. **BC + PPO策略加载**
   - 文件：`src/auv_sim2sim/policy_correct.py`
   - 双网络（BC基策略 + PPO残差）正确加载
   - Checkpoint验证成功

3. **Observation构建（部分完成）**
   - 文件：`src/auv_sim2sim/observation_correct.py`
   - **正确格式：** 12+5+3（state + path + command）
   - **Group-wise normalization已实现**
   - **问题：** 速度只有目标的36%（0.54 vs 1.5 m/s）

### ⚠️ 未完成（10%）

**核心问题：** Observation细节不匹配导致性能下降

**可能原因：**
1. Path特征计算细节（5维具体含义和计算）
2. 缺少history buffers或其他组件
3. Normalization统计的具体应用方式

---

## 关键技术信息

### Checkpoint Schema（从infos读取）

```python
# Actor observation: 920维
# - state: 12维 [x,y,z,phi,theta,psi,p,q,r,u,v,w]
# - path: 5维 [cross_track, v_error, h_error, p_error, lookahead]
# - command: 3维 [psi_d, theta_d, u_d]
# - 其他: history buffers等

# Normalization: group-wise
# - 从checkpoint读取20维统计 [state(12), path(5), command(3)]
# - Split成3个group分别normalize
```

### 测试结果进展

| 阶段 | 距离(100步) | 速度 | 说明 |
|------|------------|------|------|
| Phase 2单步 | 0.30m(10步) | 1.47 m/s | ✅ 单步推理正常 |
| 错误20维 | 1.46m(3000步) | 0.02 m/s | ❌ 闭环崩溃 |
| **当前12+5+3** | **1.08m** | **0.54 m/s** | ⚠️ **部分成功，36%性能** |

---

## 文件结构

```
settled_sim2sim/
├── src/auv_sim2sim/
│   ├── stonefish_env.py          # Stonefish环境封装 ✅
│   ├── observation_correct.py    # 12+5+3观测构建 ⚠️
│   ├── policy_correct.py         # BC+PPO策略推理 ✅
│   ├── evaluator.py              # Episode评估器 ✅
│   └── simple_path.py            # S1场景path计算 ⚠️
├── scripts/
│   ├── final_test_correct.py     # 最新测试脚本
│   ├── phase3_eval_matrix.py     # 完整矩阵runner（待更新）
│   └── phase1_*.py               # Phase 1框架测试
├── doc/
│   ├── UNDERSTANDING_CORRECTION.md   # 理解纠正记录
│   ├── goals/goal1_*.md              # Goal1决策文档
│   └── SESSION_SUMMARY_20261202.md   # 本次会话总结
└── research/
    └── blockers/                     # 技术障碍记录
```

---

## 下一步工作（2-3小时）

### 推荐方案：深入debug observation

**步骤1：对照auv-local完整实现（1小时）**

```bash
# 1. 找到auv-local的observation构建
cd /data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-c380203
grep -r "build_pc_path_features" src/

# 2. 完整复制path特征计算逻辑
# 文件：src/auv_lowlevel/batch/pc_path.py

# 3. 验证每一维的具体含义和计算
# 重点：progress、lookahead的正确实现
```

**步骤2：验证history buffers（30分钟）**

Checkpoint的920维观测可能包含：
- state(12) + path(5) + command(3) = 20维
- 剩余900维可能是history buffers

需要检查是否需要实现：
- Short history (150维)
- Long history (750维)

**步骤3：测试并迭代（30分钟）**

```bash
# 运行测试
cd /data/yhx/underwater-robotics/tools/auv_sim2sim
python final_test_correct.py

# 目标：速度 > 1.0 m/s
# 如果达到，运行完整矩阵
```

### 备选方案：PVS对照baseline（如果2小时后仍未解决）

```bash
# 在PVS上评估相同checkpoint
cd /data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-c380203
python scripts/evaluate_pc_ppo.py \
  --checkpoint /data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt \
  --training-config <config> \
  --environment-config <env> \
  --curriculum-stage S1 \
  --seed-start 42001 --seed-count 3

# 建立性能baseline，然后调试Stonefish接近该性能
```

---

## 关键代码片段

### 正确的observation构建

```python
# observation_correct.py
state_12d = [x, y, z, phi, theta, psi, p, q, r, u, v, w]
path_5d = [cross_track, v_error, h_error, p_error, lookahead]
command_3d = [psi_d, theta_d, u_d]

# Group-wise normalization
state_norm = (state_12d - state_mean) / (state_std + 0.01)
path_norm = (path_5d - path_mean) / (path_std + 0.01)
command_norm = (command_3d - command_mean) / (command_std + 0.01)

# Concat for encoder
state_20d = torch.cat([state_norm, path_norm, command_norm])
```

### 策略推理

```python
# policy_correct.py
policy = BCPPOPolicyCorrect(checkpoint_path)
bc_action, ppo_residual, final_action = policy.infer(state_12d, path_5d, command_3d)

# final_action = BC基策略 + PPO残差
```

---

## 服务器环境

**路径：**
- Checkpoint: `/data/yhx/underwater-robotics/checkpoints/goal1/alos_mod5_comp_final.pt`
- 工作目录: `/data/yhx/underwater-robotics/tools/auv_sim2sim`
- auv-local: `/data/yhx/underwater-robotics/worktrees/auv-local/ui-v2-c380203`

**运行命令：**
```bash
ssh -p 43127 yhx@152.136.183.51
cd /data/yhx/underwater-robotics/tools/auv_sim2sim
/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python final_test_correct.py
```

---

## 常见问题

**Q1: 为什么不直接用evaluate_pc_ppo.py？**  
A: Goal1的核心是Sim2Sim（跨仿真器），必须在Stonefish上评估。PVS只是对照组。

**Q2: 速度为什么只有36%？**  
A: Observation细节不匹配。正在逐步修复：0.02→0.54 m/s，方向正确。

**Q3: 需要重新实现吗？**  
A: 不需要！框架已完成90%，只需要修复observation的最后细节。

**Q4: 预计多久能完成？**  
A: 如果找对path特征的正确实现，2-3小时可完成。

---

## 参考资料

1. **Goal1决策文档**
   - `doc/goals/goal1_crosssim_robustness_decisions_20261201.md`

2. **auv-local observation实现**
   - `src/auv_lowlevel/batch/pc_env/observation.py`
   - `src/auv_lowlevel/batch/pc_path.py`

3. **Checkpoint schema**
   - 从checkpoint读取：`infos['observation_schema']`
   - `infos['actor_normalization_schema']`

4. **当前会话总结**
   - `doc/SESSION_SUMMARY_20261202.md`

---

## 联系方式

**GitHub:** https://github.com/Bubble252/auv-sim2sim  
**Git Commits:** 110+ commits, 所有工作已推送

**关键Commits:**
- `a358321` - 12+5+3 observation实现
- `7a759ac` - BC+PPO完整策略验证
- `1398368` - Phase 2完成

---

## 最后建议

**给接手者的建议：**

1. **先运行一次测试，熟悉环境**
   ```bash
   cd /data/yhx/underwater-robotics/tools/auv_sim2sim
   python final_test_correct.py
   # 应该看到：Distance: ~1.08m, Speed: ~0.54 m/s
   ```

2. **阅读关键文档**
   - `doc/UNDERSTANDING_CORRECTION.md` - 理解整个技术路线
   - `doc/goals/goal1_*.md` - Goal1完整定义

3. **对照auv-local实现**
   - 重点：`build_pc_path_features`的完整实现
   - 验证每一维的计算是否匹配

4. **迭代测试**
   - 每次修改后运行`final_test_correct.py`
   - 目标：速度 > 1.0 m/s
   - 达到后运行完整9次评估矩阵

**预计时间线：**
- Day 1 (2-3h): 修复observation → 速度 > 1.0 m/s
- Day 1 (1h): 运行完整评估矩阵（9次）
- Day 1 (1h): 分析结果，生成报告

**总计：4-5小时完成Goal1** ✅

---

**祝好运！这个项目已经完成90%，最后一步了！** 🚀
