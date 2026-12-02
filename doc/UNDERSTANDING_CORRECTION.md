# Goal1 正确理解与方案纠正

**日期：** 2026-12-02 04:42  
**状态：** 理解纠正

---

## 我的理解错误

### ❌ 错误理解
我以为Goal1应该：
1. Pivot到OceanSim/PVS
2. 放弃Stonefish
3. 使用evaluate_pc_ppo.py在PVS上评估

### ✅ 正确理解
Goal1实际是：
1. **Stonefish是最终目标** - Sim2Sim的核心就是跨仿真器
2. **PVS/OceanSim是对照组** - 用于验证策略本身没问题
3. **需要在Stonefish上实现完整闭环评估**

---

## 当前状态重新评估

### ✅ Phase 1-2（Stonefish方向正确）
- Stonefish C++集成 ✓
- BC + PPO策略加载 ✓
- 单步推理验证 ✓

### ⚠️ Phase 3的真正问题
**不是方向错误，而是observation格式不匹配：**

从checkpoint schema得知：
- State: **12维** [x,y,z,phi,theta,psi,p,q,r,u,v,w]
- Path: **5维** [cross_track, vertical_error, heading_error, pitch_error, lookahead_delta]
- Command: **3维** [psi_d, theta_d, u_d]
- **Normalization按group分别应用**（不是对20维整体）

我们之前的错误：
```python
# ❌ 错误：猜测20维格式 + 整体normalize
state_20d = [pos(3), att(3), ang(3), vel(3), target(3), error(3), progress(2)]
state_norm = (state_20d - mean) / std
```

正确应该是：
```python
# ✅ 正确：12+5+3分开 + 按group normalize
state_12d = [x,y,z,phi,theta,psi,p,q,r,u,v,w]
path_5d = [cross_track, vertical_error, heading_error, pitch_error, lookahead_delta]
command_3d = [psi_d, theta_d, u_d]

# 分别normalize
state_norm = normalize_group(state_12d, group='state')
path_norm = normalize_group(path_5d, group='path')
command_norm = normalize_group(command_3d, group='command')
```

---

## 修正方案

### 选项A：修复observation构建（继续Stonefish路线）

**需要做的：**
1. 修改observation.py：12+5+3分离构建
2. 修改policy_inference.py：按group分别normalize
3. 实现group-wise normalization逻辑
4. 重新测试100步、3000步

**预计时间：** 2-3小时

**优点：** 
- 完整的Stonefish闭环评估
- 真正的Sim2Sim验证

**缺点：**
- 仍可能有其他observation细节不匹配
- 需要继续调试

### 选项B：先用PVS验证策略，再转Stonefish

**步骤：**
1. 用evaluate_pc_ppo.py在PVS上评估checkpoint（对照组）
2. 确认策略本身工作正常
3. 然后回到Stonefish，知道目标性能是多少
4. 调试Stonefish直到接近PVS性能

**预计时间：** 
- PVS评估：1小时
- Stonefish调试：2-3小时

**优点：**
- 有明确的性能baseline
- 知道策略本身没问题

**缺点：**
- 需要先配置PVS环境
- 总时间可能更长

---

## 我的建议

**选择选项A** - 直接修复Stonefish的observation：

**理由：**
1. Phase 1-2已经证明框架可行
2. 现在知道了正确的observation格式（12+5+3）
3. 知道了normalization方式（按group分别）
4. 距离成功只差最后一步

**立即行动：**
1. 修改observation.py实现12+5+3分离
2. 实现group-wise normalization
3. 测试100步验证
4. 如果成功，运行完整矩阵

**预计：** 2-3小时完成

---

## 总结

- ✅ Stonefish方向**正确**
- ❌ Observation格式**错误**（20维 vs 12+5+3）
- ✅ 解决方案**明确**（按group构建和normalize）
- ⏱️ 预计2-3小时修复

明天继续！
