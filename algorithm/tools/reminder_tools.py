"""
提醒工具
设置定时提醒（吃药、喝水等）
"""
from typing import Dict, Any
import asyncio
from datetime import datetime, timedelta
from .base import Tool


class SetReminderTool(Tool):
    """定时提醒工具"""

    def __init__(self):
        super().__init__()
        self.active_reminders = []
        self._reminder_loop_task = None

    @property
    def name(self) -> str:
        return "set_reminder"

    @property
    def description(self) -> str:
        return "为老人设置定时提醒（吃药、喝水等）"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        设置定时提醒

        Args:
            args: {'minutes': int, 'task': str}

        Returns:
            自然语言回复
        """
        minutes = args.get('minutes', 30)
        task = args.get('task', '提醒')

        # 计算提醒时间
        reminder_time = datetime.now() + timedelta(minutes=minutes)

        # 添加到活动提醒列表
        reminder = {
            'task': task,
            'time': reminder_time,
            'created_at': datetime.now()
        }
        self.active_reminders.append(reminder)

        # 格式化时间
        time_str = reminder_time.strftime("%H:%M")

        return f"好的爷爷/奶奶，{time_str}我会准时提醒您{task}的，您先休息一会儿。"

    def get_active_reminders(self) -> list:
        """获取所有活动提醒"""
        return self.active_reminders

    def check_reminders(self):
        """检查并触发到期提醒（需要定期调用）"""
        now = datetime.now()
        triggered = []

        for reminder in self.active_reminders[:]:
            if now >= reminder['time']:
                triggered.append(reminder)
                self.active_reminders.remove(reminder)

        return triggered


class ListRemindersTool(Tool):
    """列出提醒工具"""

    def __init__(self, reminder_tool: SetReminderTool):
        super().__init__()
        self.reminder_tool = reminder_tool

    @property
    def name(self) -> str:
        return "list_reminders"

    @property
    def description(self) -> str:
        return "查看当前所有提醒"

    def execute(self, args: Dict[str, Any]) -> str:
        """列出所有活动提醒"""
        reminders = self.reminder_tool.get_active_reminders()

        if not reminders:
            return "爷爷/奶奶，您现在没有设置任何提醒哦。需要我帮您设置一个吗？"

        response_lines = ["爷爷/奶奶，这是您当前的提醒：\n"]
        for i, reminder in enumerate(reminders, 1):
            time_str = reminder['time'].strftime("%H:%M")
            response_lines.append(
                f"{i}. {time_str} - {reminder['task']}"
            )

        return '\n'.join(response_lines)
