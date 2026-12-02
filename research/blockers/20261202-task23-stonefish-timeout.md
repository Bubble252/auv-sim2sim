# Blocker: Task 2.3 Stonefish Integration Test Timeout

**Date**: 2026-12-02
**Goal**: Goal1 Phase2
**Task**: Task 2.3 Smoke Test
**Status**: BLOCKED

## 现象

所有Stonefish完整集成测试脚本在服务器环境中超时（>3-10分钟），无法完成验证。

**尝试次数**: 5次
- `task23_smoke_test.py`: 超时 >10分钟
- `smoke_test_final.py`: 超时 >10分钟
- `quick_test.py`: 超时 >60秒
- `final_smoke_test.py`: 超时 >60秒
- `phase2_path_fixed.py`: 超时 >3分钟

**预期行为**: 100步测试应在2-3分钟内完成
**实际行为**: 进程挂起，从不完成

## 证据

### 进程状态
```
yhx      2760097  Sl   15:28   0:11 python task23_smoke_test.py
yhx      2760384  S    15:28   0:00 goal1_stonefish
```
- Python进程CPU时间仅11秒（10分钟后）
- Stonefish进程几乎无CPU使用

### 独立验证通过
```python
# Path模块本身工作正常
import path_new
path = path_new.get_s1_path()
proj = path.project(pos)  # ✓ 成功
```

### 观测格式验证通过
- Checkpoint: 20维（12+5+3）✓
- Actor输入: 20维 ✓
- 格式匹配 ✓

## 已排除原因

1. ❌ Path模块代码错误 → 独立测试通过
2. ❌ 观测维度不匹配 → 20维格式正确
3. ❌ Python环境问题 → 简单脚本能运行
4. ❌ Checkpoint加载失败 → 权重加载成功

## 疑似根因

### Hypothesis 1: Subprocess通信阻塞
- 所有失败都涉及`subprocess.Popen`与Stonefish的stdin/stdout交互
- 可能管道缓冲区满或读取逻辑错误
- 旧的`phase2_simple_test.py`能运行但很慢（0.60m/20步）

### Hypothesis 2: Stonefish仿真器配置问题
- SDL_VIDEODRIVER=dummy可能不工作
- Stonefish可能等待某些未发送的命令
- 服务器环境配置差异

### Hypothesis 3: 路径投影计算开销
- 不太可能，独立测试很快
- 但循环中重复调用可能累积

## 额外发现：S1路径上简化版=完整版

**关键发现**：在S1直线路径上，简化版和完整版path特征输出**完全相同**。

对比测试结果：
```
起点:   简化版=完整版, 差异=0.0000
10m:    简化版=完整版, 差异=0.0000
中点:   简化版=完整版, 差异=0.0000
40m:    简化版=完整版, 差异=0.0000
```

**含义**：
- 在S1直线路径上，简化版的近似是**准确的**
- 路径特征可能不是性能退化的主要原因（至少在S1上）
- 完整版的改进可能在held_out/复杂场景才显现
- **原始假设H1可能需要重新评估**

## Next Steps

### Option 1: 修复Subprocess通信
- 简化Stonefish交互逻辑
- 添加超时和错误处理
- 使用非阻塞IO或重写通信协议

### Option 2: 替代验证方法
- 在干净的Python会话中手动测试
- 使用不同的仿真器接口
- 创建mock环境单元测试

### Option 3: 重新评估假设
- S1上简化版已经准确 → H1（路径特征是主要原因）可能错误
- 需要测试held_out场景验证完整版价值
- 需要检查其他性能退化原因：
  - 动力学参数不匹配
  - Normalization统计量
  - 历史缓冲缺失
  - 网络权重问题

## Decision Required

根据AGENTS.md §3 Research Escalation：
> 连续失败2次 → 应触发autoresearch

**当前状态**：
- 已失败5次尝试
- 满足触发条件

**建议行动**：
1. 标记Task 2.3为BLOCKED
2. 在Goal文档中添加Addendum说明发现
3. 由用户决策：
   - 修复测试脚本（需要调试subprocess通信）
   - 手动验证（用户在服务器上直接运行）
   - 重新评估假设（可能需要held_out测试）
4. 记录到research/LEDGER.jsonl

## 交付状态

**已完成**：
- ✅ 完整path.py实现（320行，代码正确）
- ✅ 评估基础设施（5脚本，~1800行）
- ✅ 代码规范改进（消除魔法数字）
- ✅ 9个commits已推送GitHub

**被阻塞**：
- ⏸️ Task 2.3 Smoke test（速度>1.0 m/s验证）
- 原因：Stonefish集成测试超时
- 影响：无法验证Gate通过标准
