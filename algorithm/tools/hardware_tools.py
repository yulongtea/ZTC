"""
硬件控制模拟工具
仅在前端展示响应，不实际控制硬件
"""
from typing import Dict, Any
from .base import Tool


class TurnOnLightTool(Tool):
    """开灯控制工具 - 仅前端展示"""

    @property
    def name(self) -> str:
        return "turn_on_light"

    @property
    def description(self) -> str:
        return "打开指定房间的灯"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        模拟开灯操作

        Args:
            args: {'location': str, 'action': str(可选)}

        Returns:
            自然语言回复
        """
        location = args.get('location', '客厅')
        action = args.get('action', '打开')

        # 不实际控制硬件，只返回消息
        return f"好的，已帮您{action}{location}的灯。"


class AdjustACTool(Tool):
    """空调调节工具 - 仅前端展示"""

    @property
    def name(self) -> str:
        return "adjust_ac"

    @property
    def description(self) -> str:
        return "调节空调温度和模式"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        模拟空调调节操作

        Args:
            args: {'temperature': int, 'mode': str}

        Returns:
            自然语言回复
        """
        action = args.get('action')
        if action == '关闭':
            return "好的，已帮您关闭空调。"

        temperature = args.get('temperature', 26)
        mode = args.get('mode', '制冷')

        mode_map = {
            '制冷': '制冷',
            '制热': '制热',
            '除湿': '除湿',
            '送风': '送风'
        }

        mode_str = mode_map.get(mode, mode)

        # 健康建议
        if temperature < 20:
            advice = "温度有点低，注意保暖哦。"
        elif temperature > 28:
            advice = "温度有点高，小心别着凉。"
        else:
            advice = "温度很舒适。"

        return f"好的，已将空调调至{temperature}度{mode_str}模式。{advice}"


class OpenCurtainTool(Tool):
    """窗帘控制工具 - 仅前端展示"""

    @property
    def name(self) -> str:
        return "open_curtain"

    @property
    def description(self) -> str:
        return "打开或关闭窗帘"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        模拟窗帘控制

        Args:
            args: {'location': str, 'action': str}

        Returns:
            自然语言回复
        """
        location = args.get('location', '客厅')
        action = args.get('action', '打开')

        return f"好的，已帮您{action}{location}的窗帘。"


class ControlTVTool(Tool):
    """电视控制工具 - 仅前端展示"""

    @property
    def name(self) -> str:
        return "control_tv"

    @property
    def description(self) -> str:
        return "控制电视开关和频道"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        模拟电视控制

        Args:
            args: {'action': str, 'channel': int(可选)}

        Returns:
            自然语言回复
        """
        if 'channel' in args:
            channel = args['channel']
            return f"好的，已帮您切换到第{channel}频道。"

        action = args.get('action', '打开')

        if action == '打开':
            return "好的，已帮您打开电视。您可以告诉我想看哪个频道。"
        elif action == '关闭':
            return "好的，已帮您关闭电视。"
        else:
            return "好的，已帮您操作电视。"


class PlayMusicTool(Tool):
    """音乐播放工具 - 仅前端展示"""

    @property
    def name(self) -> str:
        return "play_music"

    @property
    def description(self) -> str:
        return "播放音乐"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        模拟音乐播放

        Args:
            args: {'song': str(可选), 'genre': str(可选)}

        Returns:
            自然语言回复
        """
        action = args.get('action')
        if action == '关闭':
            return "好的，已帮您关闭音乐。"

        song = args.get('song', '')
        genre = args.get('genre', '轻音乐')

        if song:
            return f"好的，正在为您播放《{song}》"
        else:
            return f"好的，正在为您播放{genre}，希望您喜欢。"
