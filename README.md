# AUV Sim2Sim - Stonefish验证项目

跨仿真器鲁棒性评估：验证策略从PVS到Stonefish的迁移性能。

## 当前状态

**阶段**: Goal1 Phase2  
**进度**: 代码100%完成，验证被阻塞  
**最后更新**: 2026-12-02

### 快速链接

- **📋 完整交接文档**: [HANDOVER.md](HANDOVER.md) ← **从这里开始**
- **📖 Goal规划**: [doc/goals/goal1_phase2_formal_evaluation_20261202.md](doc/goals/goal1_phase2_formal_evaluation_20261202.md)
- **🚨 Blocker**: [research/blockers/20261202-task23-stonefish-timeout.md](research/blockers/20261202-task23-stonefish-timeout.md)
- **📊 当前状态**: [.lemanon/state/current.md](.lemanon/state/current.md)

## 核心代码

```
src/auv_sim2sim/path.py              # 完整路径投影系统
scripts/generate_eval_matrix.py      # 评估矩阵生成器
scripts/check_eval_protocol.py       # 协议检查器
scripts/run_eval_matrix.py           # 批量运行器
scripts/aggregate_results.py         # 结果汇总器
scripts/audit_eval_artifacts.py      # 产物审计器
```

## 快速开始

### 在服务器上验证

```bash
ssh yhx@152.136.183.51 -p 43127
cd /data/yhx/underwater-robotics/tools/auv_sim2sim
/data/yhx/underwater-robotics/envs/venvs/isaaclab/bin/python minimal_path_test.py
```

### 本地开发

```bash
cd /home/bubble/水下机器人/settled_sim2sim

# 查看完整交接文档
cat HANDOVER.md

# 查看当前状态
cat .lemanon/state/current.md

# 查看blocker
cat research/blockers/20261202-task23-stonefish-timeout.md
```

## 关键发现 ⚠️

**S1路径上简化版=完整版**（差异0.0000）

这意味着在S1直线路径上，路径特征可能不是性能退化的主要原因。

## 下一步（需要决策）

请阅读 [HANDOVER.md](HANDOVER.md) 了解3个可选路径。

---

**维护者**: AUV Team  
**最后commit**: 09a5a00
