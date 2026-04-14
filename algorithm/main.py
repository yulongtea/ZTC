#!/usr/bin/env python3
"""
智护长伴 - 端侧康养智能体
主入口文件

根据比赛要求，入口函数名为run，所在程序名为main
"""
import os
import sys
import time
import argparse
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 导入模块
try:
    from algorithm.agent import get_brain, get_tool_router, get_database
    from algorithm.pipelines import get_fall_detector, get_audio_pipeline, create_mock_detector
    print("SUCCESS: 模块导入成功")
except ImportError as e:
    print(f"ERROR: 模块导入失败: {e}")
    sys.exit(1)


def run(mode: str = "web", use_mock: bool = False, enable_yolo: bool = False):
    """
    主入口函数 - 按照比赛要求命名

    Args:
        mode: 运行模式
            - "web": 启动Web服务器（默认）
            - "cli": 启动命令行交互界面
            - "demo": 运行演示模式
        use_mock: 是否使用模拟模式（没有模型文件时使用）

    Returns:
        int: 退出码（0表示成功）
    """
    print("=" * 60)
    print("智护长伴 - 端侧康养智能体")
    print("=" * 60)
    print(f"运行模式: {mode}")
    print(f"模拟模式: {use_mock}")
    print("=" * 60)

    try:
        runtime = None

        print("\n正在初始化服务...")
        success = initialize_services(use_mock)

        if not success:
            print("\n[ERROR] 服务初始化失败")
            return 1

        print("\n[OK] 所有服务初始化完成\n")

        # 根据模式启动相应功能
        if mode == "web":
            try:
                from algorithm.core.runtime import EventRuntime
                runtime = EventRuntime.create()
                runtime.start(use_mock_audio=use_mock, use_mock_video=(use_mock or (not enable_yolo)))

                from algorithm.aslive_api import server as web_server
                web_server.set_ui_queue(runtime.ui_queue)
                print("[OK] 事件总线运行时已启动")
            except Exception as e:
                print(f"[WARN] 事件总线运行时启动失败: {e}")
            return run_web_server()
        elif mode == "cli":
            return run_cli_interface()
        elif mode == "demo":
            return run_demo()
        else:
            print(f"未知的运行模式: {mode}")
            return 1

    except KeyboardInterrupt:
        print("\n\n正在停止服务...")
        cleanup()
        try:
            if 'runtime' in locals() and runtime is not None:
                runtime.stop()
        except Exception:
            pass
        print("服务已停止")
        return 0
    except Exception as e:
        print(f"\n[ERROR] 运行出错: {e}")
        import traceback
        traceback.print_exc()
        return 1


def initialize_services(use_mock: bool = False) -> bool:
    """
    初始化所有服务

    Args:
        use_mock: 是否使用模拟模式

    Returns:
        bool: 是否成功初始化
    """
    try:
        # 创建必要的目录
        os.makedirs("data", exist_ok=True)
        os.makedirs("models", exist_ok=True)

        # 初始化数据库
        print("正在初始化数据库...")
        db = get_database()
        print("  [OK] 数据库初始化完成")

        # 初始化大脑（如果模型不存在会自动处理）
        print("正在初始化AI大脑...")
        try:
            brain = get_brain()
            print("  [OK] AI大脑初始化完成")
        except FileNotFoundError:
            if use_mock:
                print("  [WARN] 模型文件不存在，使用模拟模式")
            else:
                raise

        # 初始化工具路由器
        print("正在初始化工具路由器...")
        router = get_tool_router()
        print("  [OK] 工具路由器初始化完成")

        # 初始化跌倒检测器
        print("正在初始化跌倒检测器...")
        if use_mock:
            fall_detector = create_mock_detector()
            print("  [OK] 模拟跌倒检测器初始化完成")
        else:
            fall_detector = get_fall_detector()
            print("  [OK] 跌倒检测器初始化完成")

        # 初始化音频流水线
        print("正在初始化音频流水线...")
        audio_pipeline = get_audio_pipeline(use_mock=use_mock)
        print("  [OK] 音频流水线初始化完成")

        return True

    except Exception as e:
        print(f"  [ERROR] 初始化失败: {e}")
        return False


def run_web_server():
    """启动Web服务器"""
    from algorithm.aslive_api.server import app
    import uvicorn

    print("\n" + "=" * 60)
    print("Web服务器模式")
    print("=" * 60)
    print("服务器地址: http://localhost:8000")
    print("API文档: http://localhost:8000/docs")
    print("按 Ctrl+C 停止服务器")
    print("=" * 60 + "\n")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )

    return 0


def run_cli_interface():
    """启动命令行交互界面"""
    print("\n" + "=" * 60)
    print("命令行交互模式")
    print("=" * 60)
    print("输入 'quit' 或 'exit' 退出")
    print("=" * 60 + "\n")

    brain = get_brain()
    router = get_tool_router()
    db = get_database()

    # 打印欢迎消息
    welcome_msg = """爷爷/奶奶，您好！我是智护长伴，您的贴心小助手。

我可以帮您：
- 记录血压、血糖、心率等健康数据
- 提醒您按时吃药
- 告诉您今天的天气
- 在紧急情况下联系您的家人
- 陪您聊天解闷

有什么可以帮您的吗？"""

    print(welcome_msg)
    print("-" * 60)

    session_id = "cli_session"

    try:
        while True:
            try:
                # 获取用户输入
                user_input = input("\n您: ").strip()

                if not user_input:
                    continue

                if user_input.lower() in ['quit', 'exit', '退出', '再见']:
                    print("\n智护长伴: 再见爷爷/奶奶，祝您身体健康！")
                    break

                # 保存用户消息
                db.add_conversation('user', user_input, session_id)

                # 检查工具调用
                tool_result = router.route(user_input)

                if tool_result:
                    response = tool_result['response']
                    tool_used = tool_result.get('tool', 'unknown')
                    if tool_used != 'greeting':
                        print(f"\n智护长伴: {response}")
                else:
                    # 使用大脑生成回复
                    response = brain.chat(user_input, session_id)
                    print(f"\n智护长伴: {response}")

                # 保存助手回复
                db.add_conversation('assistant', response, session_id)

            except EOFError:
                break
            except Exception as e:
                print(f"\n✗ 处理出错: {e}")

        return 0

    finally:
        cleanup()


def run_demo():
    """运行演示模式"""
    print("\n" + "=" * 60)
    print("演示模式 - 展示系统功能")
    print("=" * 60 + "\n")

    brain = get_brain()
    router = get_tool_router()
    db = get_database()

    # 演示场景
    scenarios = [
        {
            "name": "问候场景",
            "input": "你好",
            "description": "测试智能体的问候功能"
        },
        {
            "name": "健康记录场景",
            "input": "记录血压：125/82",
            "description": "测试血压记录功能"
        },
        {
            "name": "天气查询场景",
            "input": "今天天气怎么样？",
            "description": "测试天气查询功能"
        },
        {
            "name": "用药提醒场景",
            "input": "查看我的用药提醒",
            "description": "测试用药提醒查询功能"
        },
        {
            "name": "紧急求助场景",
            "input": "救命！我需要帮助！",
            "description": "测试紧急求助功能"
        }
    ]

    for i, scenario in enumerate(scenarios, 1):
        print(f"\n【场景 {i}】{scenario['name']}")
        print(f"说明: {scenario['description']}")
        print(f"输入: {scenario['input']}")
        print("-" * 60)

        try:
            # 处理输入
            tool_result = router.route(scenario['input'])

            if tool_result:
                response = tool_result['response']
            else:
                response = brain.chat(scenario['input'])

            print(f"回复: {response}")

        except Exception as e:
            print(f"✗ 场景执行失败: {e}")

        time.sleep(1)

    print("\n" + "=" * 60)
    print("演示完成")
    print("=" * 60)

    return 0


def cleanup():
    """清理资源"""
    try:
        db = get_database()
        db.close()
        print("[OK] 数据库连接已关闭")
    except:
        pass


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description="智护长伴 - 端侧康养智能体"
    )
    parser.add_argument(
        '--mode',
        choices=['web', 'cli', 'demo'],
        default='web',
        help='运行模式：web(Web服务器)、cli(命令行)、demo(演示)'
    )
    parser.add_argument(
        '--use-mock',
        action='store_true',
        help='使用模拟模式（不需要模型文件）'
    )
    parser.add_argument(
        '--enable-yolo',
        action='store_true',
        help='启用YOLO视觉检测（默认暂停）'
    )

    args = parser.parse_args()

    # 调用run入口函数
    return run(mode=args.mode, use_mock=args.use_mock, enable_yolo=args.enable_yolo)


if __name__ == "__main__":
    sys.exit(main())
