# Current State - Goal1 Sim2Sim

**Last Updated**: 2026-12-02 15:30
**Commit**: b3d46e0
**Branch**: main

---

## Active Work

**Goal**: Goal1 Phase 2 - Stonefish 完整测评矩阵与 PVS 基线对比
**Status**: Task 2.1 完成，路径投影已修复，待服务器验证
**Phase**: Phase 2 - 观测修正与 Smoke (2-3h)

---

## Recent Changes (Session 2026-12-02 15:00-15:30)

### Task 2.1 完成 ✅ (commit b3d46e0)

1. **新增 `src/auv_sim2sim/path.py`**：完整路径投影系统
   - `StraightLinePath`: 通用直线路径类（支持任意起终点）
   - `PathProjection`: 投影结果数据类（兼容 BatchedPathProjection 接口）
   - `build_pc_path_features()`: 8D 路径特征构建（参考 auv-local/pc_path.py）
   - `wrap_angle()`: 角度归一化到 [-π, π]
   - `get_s1_path()`, `get_held_out_path()`: 场景工厂函数

2. **更新 `src/auv_sim2sim/observation_correct.py`**：
   - 替换 `simple_path.py` 导入为 `path.py`
   - 添加 `scenario` 参数，支持 S1/S2/held_out
   - `build_path_5d()` 使用完整投影 + 正确的 5D 特征提取 (indices 0,1,2,3,7)
   - 修复切线坐标系、lookahead 逻辑、横向误差计算

3. **更新 `scripts/final_test_correct.py`**：
   - 传入 `scenario='S1'` 参数

4. **新增 `doc/goals/goal1_phase2_formal_evaluation_20261202.md`**：
   - 完整测评矩阵规划（Smoke → Screen → Formal）
   - 30-cell 评估矩阵（3 scenarios × 5 seeds × 2 simulators）
   - 基础设施需求清单（评估矩阵生成器、协议审计器、配对分析）

### 关键改进

- **路径投影精度**：从 S1 专用简化版升级为完整投影
  - 正确的切线坐标系计算（tangent heading/pitch from vector）
  - 准确的横向误差（使用叉乘计算 signed cross-track）
  - 完整的 lookahead 逻辑（3m 前瞻点）
  - 进度比例与剩余比例计算

- **接口兼容性**：与 auv-local/pc_path.py 保持一致
  - `PathProjection` 数据类匹配 `BatchedPathProjection` 接口
  - `build_pc_path_features()` 返回标准 8D 特征
  - 5D 特征提取使用正确的 indices (0,1,2,3,7)

---

## Next Actions

### Task 2.2: 历史缓冲验证（0.5h，可选）

**目标**：确认 920-dim observation 中的 ~900 dims 是否为必需历史

**步骤**：
1. 检查 checkpoint infos 中的 observation 结构
2. 如果历史是可选的，标记为 future work
3. 如果历史是必需的，实现短历史（150）+ 长历史（750）

**决策点**：
- 如果路径修复后速度 > 1.0 m/s → 历史可选，跳过
- 如果速度仍 < 0.8 m/s → 实现历史缓冲

### Task 2.3: Smoke Test（1h，需要服务器）

**目标**：验证路径修复效果，速度 > 1.0 m/s

**运行命令**（服务器环境）：
```bash
cd /data/yhx/underwater-robotics/tools/auv_sim2sim
python scripts/final_test_correct.py
```

**成功标准**：
- 速度 > 1.0 m/s（理想 1.5 m/s）
- 100-step 距离 > 2.0m
- 无 NaN/Inf/崩溃

**失败处理**：
- 速度 < 0.8 m/s 连续 2 次 → 触发 autoresearch
- 检查历史缓冲、动力学参数、normalization stats

---

## Key Files Modified

### 本次 commit (b3d46e0)
- `src/auv_sim2sim/path.py` ✨ 新增（320 行）
- `src/auv_sim2sim/observation_correct.py` 🔧 更新（+40 行）
- `scripts/final_test_correct.py` 🔧 更新（+1 行）
- `doc/goals/goal1_phase2_formal_evaluation_20261202.md` ✨ 新增（652 行）

### 历史文件
- `src/auv_sim2sim/policy_correct.py` (已有)
- `src/auv_sim2sim/stonefish_env.py` (已有)
- `doc/UNDERSTANDING_CORRECTION.md` (已有)

---

## Open Questions

1. ✅ **已解决**：路径特征顺序 → 确认为 [0,1,2,3,7] from 8D
2. ⏳ **待验证**：920-dim observation 是否包含历史缓冲？
3. ⏳ **待测试**：路径修复后速度能否达到 > 1.0 m/s？
4. 📋 **规划中**：是否需要与 PVS baseline 对比？

---

## Blockers

**None** - 代码已修复，待服务器环境验证

---

## Notes for Next Session

1. **立即执行**（服务器）：
   - 运行 `final_test_correct.py` smoke test
   - 确认速度 > 1.0 m/s

2. **如果 smoke 通过**：
   - 进入 Phase 3 Screen（12 cells）
   - 生成评估矩阵配置文件

3. **如果 smoke 失败**：
   - 检查历史缓冲需求
   - 触发 autoresearch（如连续失败 2 次）

4. **下一阶段准备**：
   - 实现评估矩阵生成器（`scripts/generate_eval_matrix.py`）
   - 实现协议检查器（`scripts/check_eval_protocol.py`）
   - 实现产物审计器（`scripts/audit_eval_artifacts.py`）

---

## Reference

- **Goal 文档**: `doc/goals/goal1_phase2_formal_evaluation_20261202.md`
- **参考实现**: `/home/bubble/水下机器人/settled_局部规划器_反应式/src/auv_lowlevel/batch/pc_path.py`
- **测评标准**: Goal182 formal evaluation (Goal182_result_20261116.md)
