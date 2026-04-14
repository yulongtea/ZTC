"""
Pipeline基类
定义事件生产者和消费者的抽象接口
"""
import multiprocessing
import time
from abc import ABC, abstractmethod
from typing import Optional
from .event_bus import EventBus
from .event_packet import EventPacket


class EventProducer(multiprocessing.Process):
    """
    事件生产者基类

    VideoPipeline和AudioPipeline继承此类
    """

    def __init__(self, event_bus: EventBus, name: str = "Producer"):
        super().__init__()
        self.event_bus = event_bus
        self.name = name
        self.running = multiprocessing.Event()
        self._stop_requested = multiprocessing.Event()

    def run(self):
        """进程主循环"""
        print(f"[{self.name}] Starting...")
        self.running.set()
        self._stop_requested.clear()

        try:
            # 初始化
            self.initialize()

            # 主循环
            while not self._stop_requested.is_set():
                try:
                    self.process()
                except Exception as e:
                    print(f"[{self.name}] Error in process: {e}")
                    time.sleep(1)  # 出错后稍等再继续

        except KeyboardInterrupt:
            pass
        finally:
            # 清理
            self.cleanup()
            self.running.clear()
            print(f"[{self.name}] Stopped.")

    def stop(self):
        """请求停止进程"""
        self._stop_requested.set()
        # 等待进程结束
        self.join(timeout=5)

    @abstractmethod
    def initialize(self):
        """子类实现：初始化资源"""
        pass

    @abstractmethod
    def process(self):
        """子类实现：处理逻辑（会被循环调用）"""
        pass

    def cleanup(self):
        """子类可重写：清理资源"""
        pass

    def send_event(self, event: EventPacket):
        """
        发送事件到总线

        Args:
            event: 事件包
        """
        self.event_bus.put(event)


class EventConsumer(multiprocessing.Process):
    """
    事件消费者基类

    AgentPipeline继承此类
    """

    def __init__(self, event_bus: EventBus, name: str = "Consumer"):
        super().__init__()
        self.event_bus = event_bus
        self.name = name
        self.running = multiprocessing.Event()
        self._stop_requested = multiprocessing.Event()

    def run(self):
        """进程主循环"""
        print(f"[{self.name}] Starting...")
        self.running.set()
        self._stop_requested.clear()

        try:
            # 初始化
            self.initialize()

            # 主循环：持续从队列获取事件
            while not self._stop_requested.is_set():
                try:
                    event = self.event_bus.get(timeout=1.0)

                    if event is not None:
                        self.handle_event(event)
                    elif self._stop_requested.is_set():
                        break

                except Exception as e:
                    print(f"[{self.name}] Error handling event: {e}")
                    time.sleep(0.1)  # 短暂等待后继续

        except KeyboardInterrupt:
            pass
        finally:
            # 清理
            self.cleanup()
            self.running.clear()
            print(f"[{self.name}] Stopped.")

    def stop(self):
        """请求停止进程"""
        self._stop_requested.set()
        # 等待进程结束
        self.join(timeout=5)

    @abstractmethod
    def initialize(self):
        """子类实现：初始化资源"""
        pass

    @abstractmethod
    def handle_event(self, event: EventPacket):
        """子类实现：事件处理逻辑"""
        pass

    def cleanup(self):
        """子类可重写：清理资源"""
        pass
