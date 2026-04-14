"""
事件总线实现
基于multiprocessing.Queue的轻量级事件总线
"""
import multiprocessing
import queue
from typing import Optional
from .event_packet import EventPacket


class EventBus:
    """
    事件总线 - 支持优先级队列和高优事件抢占

    使用两个Queue实现优先级：
    - high_priority_queue: 存放高危事件（如跌倒检测）
    - normal_queue: 存放普通事件（如语音转写、行为提醒）

    消费者在接收时优先检查高优队列
    """

    def __init__(self):
        """初始化事件总线"""
        self.high_priority_queue = multiprocessing.Queue()
        self.normal_queue = multiprocessing.Queue()
        self._running = True

    def put(self, event: EventPacket, block: bool = True, timeout: Optional[float] = None):
        """
        发送事件到总线

        Args:
            event: 事件包
            block: 是否阻塞
            timeout: 超时时间
        """
        if not self._running:
            return

        # 根据优先级放入对应队列
        if event.priority == 'high':
            target_queue = self.high_priority_queue
        else:
            target_queue = self.normal_queue

        target_queue.put(event, block=block, timeout=timeout)

    def get(self, timeout: float = 1.0) -> Optional[EventPacket]:
        """
        从总线接收事件

        优先处理高优事件，如果没有高优事件则等待普通事件

        Args:
            timeout: 超时时间（秒）

        Returns:
            EventPacket对象，超时返回None
        """
        if not self._running:
            return None

        # 优先检查高优队列（非阻塞）
        try:
            return self.high_priority_queue.get_nowait()
        except queue.Empty:
            pass

        # 等待普通队列
        try:
            return self.normal_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def get_nowait(self) -> Optional[EventPacket]:
        """
        非阻塞接收事件

        Returns:
            EventPacket对象，没有事件返回None
        """
        if not self._running:
            return None

        # 优先检查高优队列
        try:
            return self.high_priority_queue.get_nowait()
        except queue.Empty:
            pass

        # 检查普通队列
        try:
            return self.normal_queue.get_nowait()
        except queue.Empty:
            return None

    def stop(self):
        """停止事件总线"""
        self._running = False

        # 清空队列
        while not self.high_priority_queue.empty():
            try:
                self.high_priority_queue.get_nowait()
            except queue.Empty:
                break

        while not self.normal_queue.empty():
            try:
                self.normal_queue.get_nowait()
            except queue.Empty:
                break

    def size(self) -> dict:
        """
        获取队列大小

        Returns:
            {'high': int, 'normal': int}
        """
        return {
            'high': self.high_priority_queue.qsize(),
            'normal': self.normal_queue.qsize()
        }

    def is_empty(self) -> bool:
        """检查是否所有队列为空"""
        return self.high_priority_queue.empty() and self.normal_queue.empty()
