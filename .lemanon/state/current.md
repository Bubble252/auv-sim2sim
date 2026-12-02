# Current State - Goal1 Sim2Sim

**Last Updated**: 2026-12-02 16:35
**Commit**: 2b55321
**Branch**: main

---

## Active Work

**Goal**: Goal1 Phase 2 - Stonefish 完整测评矩阵与 PVS 基线对比
**Status**: Task 2.3 BLOCKED - 等待用户决策
**Phase**: Phase 2 - 代码100%完成，验证0%完成

---

## Blocker状态

### Task 2.3 Smoke Test 被阻塞

**问题**：Stonefish集成测试超时（5次尝试，均>3分钟，预期2-3分钟）

**Blocker文档**: `research/blockers/20261202-task23-stonefish-timeout.md`

**证据**：
- Path模块独立测试通过 ✅
- 观测格式20维匹配checkpoint ✅
- **关键发现**：S1直线路径上简化版=完整版（差异0.0000）⚠️

**含义**：
- 路径特征可能不是S1性能退化的主要原因
- 完整版改进可能在held_out/复杂场景才显现
- 原始假设H1需要重新评估

**3个假设**：
1. H1_subprocess_blocking: 管道通信阻塞
2. H2_stonefish_config: 服务器环境配置问题
3. H3_simplified_path_sufficient: 简化版在S1上已足够

**Research ledger**: `research/LEDGER.jsonl` (已更新)

---

## 决策选项（需要用户选择）

### 选项A：修复测试脚本（1-2天）
- 调试subprocess stdin/stdout通信
- 重写Stonefish交互逻辑
- 添加超时和错误处理

### 选项B：手动验证（30分钟）
- 用户在服务器上直接运行测试
- 验证路径修复是否改善速度
- 最快获得结果

### 选项C：重新评估假设（1周）
- 承认S1上简化版已足够
- 测试held_out场景验证完整版价值
- 探索其他性能退化原因（动力学、normalization）

---

## 完成工作总结（本次session）

### ✅ 代码实现 (100%完成)

**Task 2.1: 路径投影系统** (commit b3d46e0)
- `src/auv_sim2sim/path.py` (320行)
  - `StraightLinePath`: 通用直线路径类
  - `build_pc_path_features()`: 8D特征计算
  - 正确的切线坐标系、lookahead、横向误差
  - 场景工厂：`get_s1_path()`, `get_held_out_path()`

**评估基础设施** (commits d680ee9, a617d07, 3e1eb88)
- 5个脚本工具链（~1800行）：
  1. `scripts/generate_eval_matrix.py` (272行) - 矩阵生成
  2. `scripts/check_eval_protocol.py` (316行) - 协议检查
  3. `scripts/run_eval_matrix.py` (282行) - 批量运行
  4. `scripts/aggregate_results.py` (327行) - 结果汇总
  5. `scripts/audit_eval_artifacts.py` (361行) - 产物审计

**代码规范改进** (commits 9e66c83, 94f552e)
- 消除所有魔法数字
- 新增常量：
  - `DEFAULT_LOOKAHEAD_M = 3.0`
  - `NUMERICAL_EPSILON = 1e-9`
  - `DEFAULT_DESIRED_SPEED_MS = 1.5`
  - `GATE_SPEED_MIN_MS = 1.0`
  - 等等

**Research记录** (commit 2b55321)
- Blocker文档
- Research ledger
- Goal Addendum

**总计**：
- 新文件：13个
- 总代码：~3700行
- Commits：10个（已推送GitHub）

### ⏸️ 验证测试 (0%完成)

**Task 2.3: Smoke Test**
- 目标：验证速度 > 1.0 m/s
- 状态：BLOCKED（Stonefish超时）
- 尝试：5次脚本，均超时

---

## Gate状态

### Phase 2 Smoke Gate
| Check | 目标 | 状态 |
|-------|------|------|
| 速度（S1） | > 1.0 m/s | ⏸️ BLOCKED |
| 数值稳定性 | 0 NaN/Inf | ✅ PASS |
| Completion | > 0.5 | ⏸️ BLOCKED |

### Phase 3 Screen Gate (已准备)
| Check | 目标 | 状态 |
|-------|------|------|
| 矩阵完整性 | 12/12 cells | ✅ 配置已生成 |
| 协议检查 | 8/8 通过 | ✅ 已验证 |
| 工具链就绪 | 5 脚本 | ✅ 已实现 |

### Phase 4 Formal Gate (已准备)
| Check | 目标 | 状态 |
|-------|------|------|
| 矩阵完整性 | 30/30 cells | ✅ 配置已生成 |
| 协议检查 | 8/8 通过 | ✅ 已验证 |

---

## 服务器部署状态

### 文件已部署
- ✅ `path_new.py` - 完整路径投影模块
- ✅ 多个测试脚本（均超时）
- ✅ 独立验证通过

### 验证结果
```
Testing path_new module...
✓ S1 path created: 50.0m
✓ Projection: progress=10.00m
✓ Path features: tensor([0.5000, 0.0000, 0.0000, -0.0000, 0.2000])
SUCCESS - module works!
```

### S1对比测试
```
起点:   简化版=完整版, 差异=0.0000
10m:    简化版=完整版, 差异=0.0000
中点:   简化版=完整版, 差异=0.0000
40m:    简化版=完整版, 差异=0.0000
```

---

## 下一步行动

### 立即需要（用户决策）

**请选择**：
1. **选项A**：我调试修复测试脚本（1-2天）
2. **选项B**：你在服务器上手动运行验证（30分钟）
3. **选项C**：重新评估假设，转向held_out测试（1周）

### 如果选择选项B（推荐）

在服务器上运行：
```bash
ssh yhx@152.136.183.51 -p 43127
cd /data/yhx/underwater-robotics/tools/auv_sim2sim

# 方法1: 使用旧的能工作的脚本
/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python phase2_simple_test.py

# 方法2: 交互式测试
/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python
>>> import path_new
>>> # ... 手动测试
```

### 如果选择选项C

需要探索：
1. 为什么旧测试速度慢（0.60m/20步 = 0.03 m/s）？
2. 动力学参数是否匹配？
3. Normalization统计是否正确？
4. 是否需要历史缓冲？

---

## 关键文件

### 本地（已提交）
- `src/auv_sim2sim/path.py` - 路径投影
- `scripts/*.py` - 评估工具链
- `configs/*.json` - 矩阵配置
- `doc/goals/goal1_phase2_formal_evaluation_20261202.md` - Goal文档
- `research/blockers/20261202-task23-stonefish-timeout.md` - Blocker
- `research/LEDGER.jsonl` - Research记录

### 服务器（已部署）
- `/data/yhx/underwater-robotics/tools/auv_sim2sim/path_new.py`
- `/data/yhx/underwater-robotics/tools/auv_sim2sim/minimal_path_test.py`
- 多个测试脚本

---

## 参考

- **Goal文档**: `doc/goals/goal1_phase2_formal_evaluation_20261202.md`
- **Blocker文档**: `research/blockers/20261202-task23-stonefish-timeout.md`
- **Research ledger**: `research/LEDGER.jsonl`
- **代码规范**: `总协调/doc/governance/CODE_STYLE.md`
- **AGENTS.md**: §3 Research Escalation
