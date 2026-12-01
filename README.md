# AUV Sim2Sim 跨仿真器鲁棒性验证

**GitHub**：https://github.com/Bubble252/auv-sim2sim

## 目标

验证PVS训练的AUV策略在Stonefish仿真器上的跨仿真器鲁棒性。

## 目录结构

```
settled_sim2sim/
├── src/auv_sim2sim/        # 核心代码
├── scripts/                 # 评估入口脚本
├── tests/                   # 测试
├── doc/                     # 文档
│   └── goals/              # Goal文档
├── research/               # Research Contract
│   ├── blockers/           # Blocker记录
│   ├── paper_reading/      # 文献阅读
│   └── LEDGER.jsonl       # Research Ledger
└── artifacts/              # 本地artifact（不提交Git）
```

## 当前状态

**Goal1决策文档**：`doc/goals/goal1_crosssim_robustness_decisions_20261201.md`

**Phase 0**：准备阶段 ⏳

## 快速开始

详见 `doc/goals/goal1_crosssim_robustness_decisions_20261201.md`

## 约束规范

- **代码风格**：`总协调/doc/governance/CODE_STYLE.md`
- **接口契约**：`总协调/doc/governance/CODE_INTERFACE_CONTRACT.md`
- **远程同步**：`总协调/doc/governance/REMOTE_CODE_SYNC.md`
