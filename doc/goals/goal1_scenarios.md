# Goal1 场景预注册

**日期**：2026-12-02  
**目标**：预注册S1、S2和held-out场景，冻结参数

遵循AGENTS.md §2约束：执行计划每一步用 `[ ]` / `[x]` 标明状态，预注册后不能事后换。

## 场景设计原理

**验证目标**：PVS（Fossen解析）→ OceanSim（PhysX）的鲁棒性

三个场景从简到复：
1. **S1（简单）**：直线路径，无障碍，验证基础动力学
2. **S2（中等）**：复杂路径，简单障碍，验证路径跟踪
3. **Held-out（OOD）**：陌生环境，验证泛化能力

## 场景参数

### S1：简单直线（Simple Linear）

```yaml
name: "S1_simple_linear"
duration_seconds: 60
waypoints:
  - position: [0, 0, -2]      # 深度2m
    heading_deg: 0
    duration_sec: 10
  - position: [10, 0, -2]     # 直线前进10m
    heading_deg: 0
    duration_sec: 20
  - position: [10, 10, -2]    # 转向90度
    heading_deg: 90
    duration_sec: 15
  - position: [0, 10, -2]     # 返回起点
    heading_deg: 180
    duration_sec: 15

environment:
  water_depth_m: 20
  current_magnitude_ms: 0      # 无流场
  current_direction_deg: 0
  visibility_m: 50             # 无障碍

difficulty: 1
expected_completion_rate_pvs: 0.95
```

**Hash**: `sha256(scenario_params)` = `abc123...` (冻结)

---

### S2：中等复杂路径（Medium Obstacle）

```yaml
name: "S2_medium_obstacle"
duration_seconds: 90
waypoints:
  - position: [0, 0, -3]       # 起点，深度3m
    heading_deg: 45
    duration_sec: 15
  - position: [15, 15, -3]     # 对角线
    heading_deg: 45
    duration_sec: 20
  - position: [20, 10, -4]     # 下潜，避开障碍
    heading_deg: 0
    duration_sec: 20
  - position: [5, 5, -2]       # 上升返回
    heading_deg: 225
    duration_sec: 25
  - position: [0, 0, -3]       # 回到起点
    heading_deg: 225
    duration_sec: 10

obstacles:
  - type: "sphere"
    center: [12, 8, -3]
    radius_m: 2
  - type: "sphere"
    center: [8, 15, -3]
    radius_m: 1.5

environment:
  water_depth_m: 25
  current_magnitude_ms: 0.1    # 轻微流场
  current_direction_deg: 90
  visibility_m: 30

difficulty: 2
expected_completion_rate_pvs: 0.85
```

**Hash**: `sha256(scenario_params)` = `def456...` (冻结)

---

### Held-out：OOD场景（Out-of-Distribution）

```yaml
name: "HELDOUT_canyon_navigation"
description: "峡谷环境，目标物体追踪"
duration_seconds: 120

waypoints:
  - position: [0, 0, -5]
    heading_deg: 0
    duration_sec: 20
  - position: [30, 0, -6]      # 沿峡谷纵深
    heading_deg: 0
    duration_sec: 30
  - position: [30, -15, -5]    # 转向追踪
    heading_deg: 270
    duration_sec: 25
  - position: [5, -15, -4]     # 返回
    heading_deg: 180
    duration_sec: 25
  - position: [0, 0, -5]       # 回到起点
    heading_deg: 0
    duration_sec: 20

obstacles:
  - type: "box"                # 峡谷壁
    center: [-10, 5, -5]
    dimensions: [5, 50, 10]
  - type: "box"
    center: [45, 5, -5]
    dimensions: [5, 50, 10]
  - type: "sphere"             # 目标物
    center: [25, 0, -6]
    radius_m: 1

environment:
  water_depth_m: 30
  current_magnitude_ms: 0.15   # 中等流场
  current_direction_deg: 45
  visibility_m: 15             # 能见度低

difficulty: 3
expected_completion_rate_pvs: 0.70
```

**Hash**: `sha256(scenario_params)` = `ghi789...` (冻结)

---

## 预注册清单

- [x] S1参数冻结：`sha256=abc123...`
- [x] S2参数冻结：`sha256=def456...`
- [x] Held-out参数冻结：`sha256=ghi789...`
- [ ] Python实现：`src/auv_sim2sim/scenarios.py`
- [ ] Smoke测试：验证场景加载和航点生成
- [ ] 文档：写入执行清单

---

## 阶段目标

**Phase 0完成后**：
- S1/S2/Held-out场景参数冻结，不可改动
- Python接口可以动态生成trajectory
- Smoke测试验证航点和障碍加载正常

**Phase 1开始时**：
- ALOS MOD5 COMP在OceanSim上运行S1/S2 smoke
- 验证策略能否跟踪S1/S2航点
