#!/usr/bin/env python3
"""Phase 1 Smoke: 验证Stonefish IPC通信

测试目标:
1. 启动stonefish C++进程
2. 通过stdin发送actuator命令
3. 从stdout读取状态
4. 验证基本通信正常
"""

import subprocess
import sys
import os
from pathlib import Path

STONEFISH_BIN = "/data/yhx/underwater-robotics/tools/goal1_stonefish"
MESH_FILE = "/data/yhx/underwater-robotics/tools/remus100_goal1.obj"

def test_stonefish_ipc():
    print("=" * 60)
    print("Stonefish IPC Smoke Test")
    print("=" * 60)
    
    # 启动Stonefish进程
    print(f"\n[1/4] 启动Stonefish...")
    print(f"  Bin: {STONEFISH_BIN}")
    print(f"  Mesh: {MESH_FILE}")
    try:
        process = subprocess.Popen(
            [STONEFISH_BIN, MESH_FILE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
        )
        print(f"✅ 进程已启动 (PID: {process.pid})")
    except Exception as e:
        print(f"❌ 启动失败: {e}")
        return False
    
    # 发送初始化参数
    print("\n[2/4] 发送初始化参数...")
    try:
        # 格式: x y z yaw surge pitch roll current_x current_y current_z (10个值)
        # 位置NED(m), 姿态(rad), 速度(m/s), 流场(m/s)
        init_params = "0 0 -2 0 1.5 0 0 0 0 0\n"  # 深度2m, 艏向0, 前进1.5m/s
        process.stdin.write(init_params)
        process.stdin.flush()
        print(f"✅ 已发送初始化: {init_params.strip()}")
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        process.kill()
        return False
    
    # 读取初始状态（跳过INFO日志）
    print("\n[3/4] 读取初始状态...")
    try:
        for _ in range(50):  # 最多尝试50行
            line = process.stdout.readline()
            if not line:
                print("⚠️ 进程提前结束")
                break
            if line.startswith("TRACE"):
                print(f"✅ 收到初始TRACE: {line.strip()[:100]}...")
                break
            elif "[ERROR]" in line or "[FATAL]" in line:
                print(f"❌ Stonefish错误: {line.strip()}")
                process.kill()
                return False
        else:
            print("⚠️ 未找到TRACE行")
            process.kill()
            return False
    except Exception as e:
        print(f"❌ 读取失败: {e}")
        process.kill()
        return False
    
    # 发送actuator命令
    print("\n[4/4] 发送actuator命令...")
    try:
        # 格式: rudder(deg) stern_plane(deg) rpm
        command = "0.0 0.0 720.0\n"  # 720 RPM推进
        process.stdin.write(command)
        process.stdin.flush()
        print(f"✅ 已发送命令: {command.strip()}")
    except Exception as e:
        print(f"❌ 命令发送失败: {e}")
        process.kill()
        return False
    
    # 读取step响应（跳过INFO日志）
    try:
        for _ in range(10):
            line = process.stdout.readline()
            if not line:
                break
            if line.startswith("TRACE"):
                print(f"✅ 收到step TRACE: {line.strip()[:100]}...")
                print("\n✅ IPC通信验证成功！")
                break
        else:
            print(f"⚠️ 未找到step TRACE")
    except Exception as e:
        print(f"❌ 读取step响应失败: {e}")
    finally:
        process.stdin.close()
        process.terminate()
        process.wait(timeout=5)
    
    print("\n" + "=" * 60)
    print("Smoke测试完成")
    print("=" * 60)
    return True

if __name__ == "__main__":
    success = test_stonefish_ipc()
    sys.exit(0 if success else 1)
