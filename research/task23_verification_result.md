# Task 2.3 验证结果

**日期**: 2026-12-02 17:10  
**测试**: 完整path投影 vs 简化path  
**结果**: ❌ **FAIL - 假设H1被证伪**

## 测试方法

基于能工作的 `phase2_simple_test.py`，仅替换path计算部分为完整投影。

**测试脚本**: `test_complete_100.py`  
**环境**: 服务器 yhx@152.136.183.51  
**Python**: isaaclab venv  

## 测试结果

### 100步运行

```
Step 0:  x=0.060m, u=1.000m/s
Step 20: x=0.660m, u=1.000m/s
Step 40: x=1.245m, u=1.000m/s
Step 60: x=1.279m, u=1.000m/s
Step 80: x=1.293m, u=1.000m/s

距离: 1.268m
实际平均速度: ~0.13 m/s (假设10Hz)
```

### 对比结果

| 版本 | 20步距离 | 100步距离 | 速度估计 |
|------|---------|----------|---------|
| 简化path | 0.60m | - | ~0.03 m/s |
| 完整path | 0.60m | 1.268m | ~0.13 m/s |
| **差异** | **0.00m** | - | **相同量级** |

## 结论

### ❌ Task 2.3 Gate: FAIL

**目标**: 速度 > 1.0 m/s  
**实际**: 速度 ≈ 0.13 m/s  
**Gate状态**: 未通过

### ❌ 假设H1被证伪

**原始假设H1**: 
> 路径特征计算错误导致性能从1.5 m/s降至0.54 m/s

**证据**:
1. ✓ S1对比测试：简化版=完整版（差异0.0000）
2. ✓ 20步实测：简化版=完整版（0.60m）
3. ✓ 100步实测：完整版速度仍然很低（0.13 m/s）

**结论**: 
- 在S1直线路径上，路径特征**不是**性能退化的主要原因
- 完整path投影**没有改善**性能
- 需要探索其他原因

## 新的假设

### H2: 动力学参数不匹配

Stonefish报告 u=1.0 m/s（body frame），但全局位移很小。可能：
- 推力映射错误
- 质量/惯性参数不匹配
- 阻力系数错误

### H3: Normalization统计量

Checkpoint的normalization可能基于不同的观测分布：
- 训练时使用PVS
- 测试时使用Stonefish
- 统计量可能不兼容

### H4: 观测特征错误

20维观测中可能有其他错误特征：
- target_command计算
- command_error计算
- progress/remaining计算

### H5: 历史缓冲缺失

原始训练可能使用920维（包含历史），当前只用20维。

## 下一步行动

### 推荐：触发Autoresearch

根据AGENTS.md §3：
- 同一Gate连续失败2次 → 触发autoresearch
- 当前假设H1已被证伪
- 需要系统性探索其他原因

### 探索方向

1. **诊断动力学**
   - 记录action输出
   - 检查推力映射
   - 对比PVS vs Stonefish动力学

2. **检查Normalization**
   - 提取checkpoint统计量
   - 对比训练时分布
   - 检查denormalization

3. **审计观测构建**
   - 逐项验证20维特征
   - 对比训练时构建逻辑
   - 寻找其他差异

4. **held_out测试**
   - 在复杂场景测试完整path
   - 验证完整版的真正价值

## 交付状态

### ✅ 代码完成

- 完整path投影实现 ✓
- 评估基础设施 ✓
- 代码规范改进 ✓
- 11个commits已推送 ✓

### ❌ 验证失败

- Task 2.3 Gate: 未通过
- 原始假设H1: 被证伪
- Phase 2: 无法进入Phase 3

### 📊 研究记录

- Blocker文档: `research/blockers/20261202-task23-stonefish-timeout.md`
- 验证结果: `research/task23_verification_result.md` (本文档)
- Research ledger: 需要更新新发现

## 参考

**测试脚本**:
- `test_complete_path.py` (20步)
- `test_complete_100.py` (100步)
- 均已部署到服务器

**验证命令**:
```bash
ssh yhx@152.136.183.51 -p 43127
cd /data/yhx/underwater-robotics/tools/auv_sim2sim
/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python test_complete_100.py
```

---

**验证完成时间**: 2026-12-02 17:10  
**下一步**: 更新Goal文档和research ledger，记录H1被证伪
