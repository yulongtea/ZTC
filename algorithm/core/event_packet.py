"""
事件包定义
定义在Event Bus中传递的标准事件格式
"""
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from time import time
from enum import Enum


class EventPriority(Enum):
    """事件优先级"""
    HIGH = "high"       # 高优事件：跌倒检测等危急情况
    NORMAL = "normal"   # 普通事件：语音转写等
    LOW = "low"         # 低优事件：久坐提醒等关怀


class EventType(Enum):
    """事件类型"""
    VIDEO_EVENT = "video_event"
    SPEECH_TEXT = "speech_text"
    SYSTEM = "system"


@dataclass
class EventPacket:
    """
    标准事件包

    所有在进程间传递的数据都采用此格式
    """
    type: str                    # 事件类型
    priority: str                # 优先级：'high', 'normal', 'low'
    timestamp: float = field(default_factory=time)  # 时间戳
    data: Dict[str, Any] = field(default_factory=dict)  # 事件具体数据

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于序列化）"""
        return {
            'type': self.type,
            'priority': self.priority,
            'timestamp': self.timestamp,
            'data': self.data
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EventPacket':
        """从字典创建事件包"""
        return cls(
            type=data['type'],
            priority=data['priority'],
            timestamp=data.get('timestamp', time()),
            data=data.get('data', {})
        )

    def __str__(self) -> str:
        """字符串表示"""
        return f"EventPacket(type={self.type}, priority={self.priority}, data={self.data})"


def create_video_event(action: str, priority: str = "normal",
                       confidence: float = 0.0, **kwargs) -> EventPacket:
    """
    创建视频事件

    Args:
        action: 动作类型（如 'fall_detected', 'sitting_too_long'）
        priority: 优先级
        confidence: 置信度
        **kwargs: 其他数据

    Returns:
        EventPacket对象
    """
    data = {
        'action': action,
        'confidence': confidence,
        **kwargs
    }

    return EventPacket(
        type=EventType.VIDEO_EVENT.value,
        priority=priority,
        data=data
    )


def create_speech_event(text: str, is_final: bool = True) -> EventPacket:
    """
    创建语音转写事件

    Args:
        text: 转写文本
        is_final: 是否为最终结果

    Returns:
        EventPacket对象
    """
    return EventPacket(
        type=EventType.SPEECH_TEXT.value,
        priority=EventPriority.NORMAL.value,
        data={
            'text': text,
            'is_final': is_final
        }
    )
