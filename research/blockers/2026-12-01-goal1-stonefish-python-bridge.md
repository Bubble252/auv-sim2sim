# Blocker: Stonefish 1.6缺少Python Bindings

**日期**：2026-12-01  
**Goal**：Goal1 - Sim2Sim跨仿真器鲁棒性验证  
**阶段**：Phase 0 准备阶段  
**严重程度**：BLOCKING（阻止Phase 1执行）

---

## 1. 现象

在Phase 0准备阶段，发现Stonefish 1.6**不提供Python bindings**，无法直接用Python调用。

**证据**：
1. 服务器测试：`python3 -c 'import stonefish'` → `ModuleNotFoundError`
2. README.md明确说明：Stonefish是C++库，只支持C++ standalone或ROS接口
3. 安装记录（`/home/bubble/水下机器人/doc/Stonefish安装记录.md`）：  
   > "尚未建立REMUS100场景和Python bridge"
4. pip中无stonefish包
5. 网络搜索未发现第三方Python bindings

**影响**：
- Goal1计划用Python加载策略checkpoint（`.pt`文件）
- 150 runs评估需要自动化Python脚本
- 现有PVS训练代码全是Python

---

## 2. 已排除项

- ❌ **官方Python bindings**：Stonefish 1.6无此功能
- ❌ **PyPI包**：不存在`pip install stonefish`
- ❌ **第三方bindings**：GitHub/Google Scholar未找到

---

## 3. 可证伪假设（Hypotheses）

### H1: 通过ROS桥接（stonefish_ros）✅ **推荐**

**描述**：  
使用官方`stonefish_ros`包，Stonefish作为ROS节点运行，Python策略通过ROS topics通信。

**可验证性**：
- [ ] 检查服务器是否已安装ROS1/ROS2
- [ ] 验证`stonefish_ros`能否在headless模式运行
- [ ] 测试Python通过rospy/rclpy收发topic
- [ ] 估算150 runs的通信开销

**优点**：
- 官方支持，稳定可靠
- ROS是机器人领域标准
- 社区有类似应用案例

**缺点**：
- 需要配置ROS环境
- 增加通信层开销

**时间估计**：2-3天（如果ROS已安装）

---

### H2: C++ wrapper + pybind11

**描述**：  
手写C++ wrapper封装Stonefish API，用pybind11生成Python bindings。

**可验证性**：
- [ ] 研究Stonefish C++ API文档
- [ ] 写最小pybind11 wrapper测试
- [ ] 编译并测试Python import

**优点**：
- 纯Python接口，无ROS依赖
- 可以精确控制暴露的API

**缺点**：
- 开发时间长（1-2周）
- 维护成本高
- Stonefish 1.6 API复杂

**时间估计**：7-14天

---

### H3: 纯C++实现 + libtorch

**描述**：  
用C++加载PyTorch模型（libtorch），C++实现整个评估循环。

**可验证性**：
- [ ] 测试libtorch加载`.pt`文件
- [ ] 用C++实现策略forward pass
- [ ] 验证与Python结果数值一致

**优点**：
- 无需Python，纯C++性能更高
- 避免Python/C++通信开销

**缺点**：
- 需要重写评估逻辑（原本是Python）
- libtorch API不如PyTorch友好
- 调试困难

**时间估计**：5-7天

---

### H4: 进程间通信（IPC）

**描述**：  
C++进程运行Stonefish，Python进程运行策略，通过共享内存/socket/文件通信。

**可验证性**：
- [ ] 设计通信协议（观测/动作/reset）
- [ ] 实现C++端Stonefish wrapper
- [ ] 实现Python端client
- [ ] 测试往返延迟

**优点**：
- Python策略代码无需改动
- 相对简单

**缺点**：
- 通信开销
- 需要设计协议
- 150 runs性能可能不够

**时间估计**：3-5天

### H5: 使用OceanSim替代Stonefish ⚠️ **重要发现**

**描述**：  
OceanSim不仅是传感器渲染工具，也是基于Isaac Sim/PhysX的完整物理仿真器，有Python 3.11接口。

**可验证性**：
- [x] 确认OceanSim有Python接口（已验证：`import isaacsim`可用）
- [x] 确认OceanSim支持headless模式（已验证：服务器smoke通过）
- [ ] 验证OceanSim能否获取状态量（位置、速度、姿态）
- [ ] 验证OceanSim动力学与Stonefish差异
- [ ] 评估OceanSim执行150 runs的性能

**优点**：
- **Python接口现成可用**，无需开发bindings
- 服务器已安装并通过验证
- 基于PhysX物理引擎，动力学可靠
- 有Python控制循环案例（smoke脚本）

**缺点**：
- **违反D2决议**（已确认"只Stonefish"）
- OceanSim主要用于传感器，水动力学建模可能不如Stonefish
- Isaac Sim启动开销大
- 需要重新评估D2的技术假设

**时间估计**：2-3天（如果D2允许pivot）

**D2决议理由复核**：
- 原决议："策略基于状态量，不需要OceanSim渲染传感器"
- **技术误判**：OceanSim不仅渲染传感器，也是完整物理仿真器
- Isaac Sim底层是PhysX，支持状态量接口（position/velocity/pose）

---

## 7. 更新的假设排序（2026-12-01 15:06）

**证据**：
- Stonefish：无Python bindings，无ROS
- OceanSim：有Python接口，已安装，headless验证通过

**新的可行性排序**：
1. **H5（OceanSim）**：✅ Python可用，服务器ready，2-3天 ← **最快路径**
2. **H4（IPC）**：⚠️ 需要开发，3-5天
3. **H3（C++）**：⚠️ 需要重写评估逻辑，5-7天
4. **H2（pybind11）**：❌ 开发时间长，7-14天
5. **H1（ROS）**：❌ 服务器无ROS

---

**优先级**：数据 → 评测 → baseline → 架构 → 文献

1. **评测**：验证服务器ROS环境 ← **当前步骤**
2. **架构**：如果有ROS，测试stonefish_ros
3. **架构**：如果无ROS，评估H3（C++）和H4（IPC）
4. **文献**：搜索Stonefish + ML论文中的实现方案

---

## 8. 技术决策建议（2026-12-01 15:06）

**关键问题**：D2决议是否需要pivot？

**选项1：坚持Stonefish（需H3或H4）**  
- 优点：符合D2决议，专注水动力学
- 缺点：需要5-7天开发，风险高
- 适用场景：水动力学差异是核心价值

**选项2：Pivot到OceanSim（H5）** ⭐ **推荐**  
- 优点：Python ready，2-3天可进Phase 1
- 缺点：需要重新确认D2决议，可能偏离"纯水动力学"目标
- 适用场景：跨仿真器鲁棒性是核心价值，动力学引擎次要

**决策依据**：
- Goal1核心目标：验证策略的**跨仿真器鲁棒性**
- D2原始理由："策略基于状态量"+"OceanSim是传感器工具"
- **技术事实**：OceanSim也提供状态量，不仅仅是传感器

**建议执行**：
1. 征询用户：是否允许pivot到OceanSim
2. 如果允许：smoke测试OceanSim状态量接口（1天）
3. 如果不允许：进入H4（IPC）实施路径（3-5天）

---

**立即执行**（2026-12-01）：
1. [ ] 检查服务器ROS1/ROS2安装状态
2. [ ] 如果有ROS，检查stonefish_ros包
3. [ ] 运行最便宜的falsification：ROS topic echo测试

**如果ROS可用**：
- 进入H1（ROS桥接）实施路径
- 更新Goal1决策文档D2说明（增加ROS桥接层）

**如果ROS不可用**：
- 评估H3（C++）和H4（IPC）
- 可能需要pivot到D2-C（OceanSim，待确认其Python支持）

---

## 6. Research Ledger Entry（待补）

等第一轮falsification实验完成后，在`research/LEDGER.jsonl`写入：
```json
{
  "date": "2026-12-01",
  "goal": "Goal1",
  "blocker_id": "stonefish-python-bridge",
  "decision": "continue | pivot | stop",
  "next": "具体行动",
  "hypothesis_tested": "H1 | H2 | H3 | H4",
  "evidence": "..."
}
```

---

**状态**：✅ **RESOLVED** (2026-12-02 09:54) → Phase 0场景定义完成 (2026-12-02 10:00)  
**负责人**：AI Agent  
**解决方案**：H5 (OceanSim)  
**验证结果**：OceanSim状态量接口smoke测试通过

**验证证据**：
- 测试脚本：`scripts/oceansim_state_smoke.py`
- 结果文件：`/data/yhx/underwater-robotics/runs/goal1_smoke/oceansim_state/result.json`
- 状态：所有5个checks全部PASS
- Position获取：✅ `[x, y, z]`
- Velocity获取：✅ `[vx, vy, vz]`
- Orientation获取：✅ `[qw, qx, qy, qz]`
- 控制输入生效：✅ 位置变化0.17米
- PhysX物理步进：✅ 正常
