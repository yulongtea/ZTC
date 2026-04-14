"""
工具系统基类
定义所有工具的抽象接口
"""
from abc import ABC, abstractmethod
from typing import Dict, Any


class Tool(ABC):
    """
    工具基类

    所有具体工具都应该继承此类并实现execute方法
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称（用于LLM调用）"""
        pass

    @property
    def description(self) -> str:
        """工具描述（可选）"""
        return ""

    @abstractmethod
    def execute(self, args: Dict[str, Any]) -> str:
        """
        执行工具

        Args:
            args: 工具参数（从LLM输出解析）

        Returns:
            str: 自然语言回复
        """
        pass

    def validate_args(self, args: Dict[str, Any]) -> bool:
        """
        验证参数（子类可重写）

        Args:
            args: 工具参数

        Returns:
            bool: 参数是否有效
        """
        return True
