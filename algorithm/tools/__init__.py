"""
工具系统模块
"""
from .base import Tool
from .executor import ToolExecutor
from .health_tools import WriteHealthDBTool, QueryHealthRecordsTool
from .reminder_tools import SetReminderTool, ListRemindersTool
from .hardware_tools import (
    TurnOnLightTool,
    AdjustACTool,
    OpenCurtainTool,
    ControlTVTool,
    PlayMusicTool
)


class CompleteToolExecutor(ToolExecutor):
    """
    完整的工具执行器
    注册所有可用工具
    """

    def _register_default_tools(self):
        """注册所有默认工具"""
        # 健康管理工具
        self.register_tool(WriteHealthDBTool())
        self.register_tool(QueryHealthRecordsTool())

        # 提醒工具
        self.reminder_tool = SetReminderTool()
        self.register_tool(self.reminder_tool)
        self.register_tool(ListRemindersTool(self.reminder_tool))

        # 硬件控制工具
        self.register_tool(TurnOnLightTool())
        self.register_tool(AdjustACTool())
        self.register_tool(OpenCurtainTool())
        self.register_tool(ControlTVTool())
        self.register_tool(PlayMusicTool())


__all__ = [
    'Tool',
    'ToolExecutor',
    'CompleteToolExecutor',
    'WriteHealthDBTool',
    'QueryHealthRecordsTool',
    'SetReminderTool',
    'ListRemindersTool',
    'TurnOnLightTool',
    'AdjustACTool',
    'OpenCurtainTool',
    'ControlTVTool',
    'PlayMusicTool',
]
