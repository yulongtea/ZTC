"""
工具路由器模块
实现正则拦截器和工具调用逻辑
"""
import re
import json
from typing import Dict, Optional, Callable, Any
from datetime import datetime, timedelta
from .memory_db import get_database
from .brain import get_brain
from algorithm.tools import CompleteToolExecutor


class ToolRouter:
    """工具路由器，拦截并处理特定意图的工具调用"""

    def __init__(self):
        """初始化工具路由器"""
        self.db = get_database()
        self.brain = get_brain()
        self.executor = CompleteToolExecutor()

        # 定义工具模式和对应的处理函数
        self.tools = {
            # 健康记录工具
            'record_blood_pressure': {
                'patterns': [
                    r'记录血压[：:]\s*(\d{2,3})/(\d{2,3})',
                    r'血压[：:]\s*(\d{2,3})/(\d{2,3})',
                    r'我的血压是\s*(\d{2,3})/(\d{2,3})'
                ],
                'handler': self._handle_blood_pressure
            },
            'record_blood_sugar': {
                'patterns': [
                    r'记录血糖[：:]\s*(\d+\.?\d*)',
                    r'血糖[：:]\s*(\d+\.?\d*)',
                    r'我的血糖是\s*(\d+\.?\d*)'
                ],
                'handler': self._handle_blood_sugar
            },
            'record_heart_rate': {
                'patterns': [
                    r'记录心率[：:]\s*(\d{2,3})',
                    r'心率[：:]\s*(\d{2,3})',
                    r'我的心率是\s*(\d{2,3})'
                ],
                'handler': self._handle_heart_rate
            },

            # 查询工具
            'query_health_records': {
                'patterns': [
                    r'查看.*?(血压|血糖|心率).*(记录|历史)',
                    r'最近的.*?(血压|血糖|心率)',
                    r'(显示|查询).*(健康记录|健康数据)'
                ],
                'handler': self._handle_query_health
            },

            # 用药管理工具
            'add_medication': {
                'patterns': [
                    r'添加.*?药.*?提醒',
                    r'设置.*?药.*?提醒',
                    r'我要吃.*?药'
                ],
                'handler': self._handle_add_medication
            },
            'list_medications': {
                'patterns': [
                    r'(查看|显示|列出).*(用药|吃药|服药).*(提醒|计划)',
                    r'我.*?吃什么药'
                ],
                'handler': self._handle_list_medications
            },

            # 紧急联系人工具
            'add_emergency_contact': {
                'patterns': [
                    r'添加.*?紧急联系人',
                    r'设置.*?紧急联系人'
                ],
                'handler': self._handle_add_emergency_contact
            },
            'list_emergency_contacts': {
                'patterns': [
                    r'(查看|显示).*(紧急联系人|联系人)'
                ],
                'handler': self._handle_list_emergency_contacts
            },

            # 天气查询（模拟）
            'query_weather': {
                'patterns': [
                    r'(今天|明天).*(天气)',
                    r'天气.*?(怎么样|如何)'
                ],
                'handler': self._handle_query_weather
            },

            # 问候工具
            'greeting': {
                'patterns': [
                    r'^(你好|您好|早上好|晚上好|早上好|下午好)$',
                    r'^(在吗|在不在|有人在吗)$'
                ],
                'handler': self._handle_greeting
            },

            'turn_on_light': {
                'patterns': [
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*(客厅|卧室|厨房|卫生间|阳台|书房)?\s*灯\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*(客厅|卧室|厨房|卫生间|阳台|书房)?\s*的?\s*(灯|灯光)\s*[。.!！?？]*$',
                ],
                'handler': self._handle_light
            },

            'adjust_ac': {
                'patterns': [
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(把|将)?\s*空调\s*(调到|调至)\s*(\d{2})\s*度\s*(制冷|制热|除湿|送风)?\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*空调\s*(\d{2})\s*度\s*(制冷|制热|除湿|送风)?\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*空调\s*[。.!！?？]*$',
                ],
                'handler': self._handle_ac
            },

            'open_curtain': {
                'patterns': [
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*(客厅|卧室|厨房|卫生间|阳台|书房)?\s*窗帘\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*(客厅|卧室|厨房|卫生间|阳台|书房)?\s*的?\s*(窗帘)\s*[。.!！?？]*$',
                ],
                'handler': self._handle_curtain
            },

            'control_tv': {
                'patterns': [
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(打开|开启|关掉|关闭)\s*电视\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(切换到|换到)\s*(\d{1,3})\s*频道\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*第?\s*(\d{1,3})\s*频道\s*[。.!！?？]*$',
                ],
                'handler': self._handle_tv
            },

            'play_music': {
                'patterns': [
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(播放|放)\s*(.+?)\s*(音乐|歌曲)?\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(来点|放点)\s*(轻音乐|儿歌|戏曲|广播|新闻)\s*[。.!！?？]*$',
                    r'^(?:请|帮我|麻烦|请帮我)?\s*(停止|关闭)\s*音乐\s*[。.!！?？]*$',
                ],
                'handler': self._handle_music
            }
        }

    def route(self, user_input: str) -> Optional[Dict[str, Any]]:
        """
        路由用户输入到相应的工具

        Args:
            user_input: 用户输入

        Returns:
            工具执行结果，如果不需要工具调用则返回None
        """
        # 首先检查是否为紧急情况
        if self.brain.detect_emergency(user_input):
            return {
                'tool': 'emergency',
                'response': self.brain.generate_emergency_response()
            }

        # 遍历所有工具
        for tool_name, tool_config in self.tools.items():
            for pattern in tool_config['patterns']:
                match = re.search(pattern, user_input, re.IGNORECASE)
                if match:
                    # 调用对应的处理函数
                    handler = tool_config['handler']
                    result = handler(user_input, match)
                    result['tool'] = tool_name
                    return result

        # 没有匹配的工具，返回None让大脑处理
        return None

    def _handle_light(self, text: str, match: re.Match) -> Dict:
        action_word = match.group(1)
        location = match.group(2) or "客厅"
        action = "打开" if action_word in ["打开", "开启"] else "关闭"

        tool = self.executor.tools.get("turn_on_light")
        if tool is None:
            return {"response": f"好的，已帮您{action}{location}的灯。"}

        args = {"location": location, "action": action}
        response = tool.execute(args)
        return {"response": response, "args": args}

    def _handle_ac(self, text: str, match: re.Match) -> Dict:
        groups = match.groups()
        action_word = None
        temperature = None
        mode = None

        if len(groups) >= 1 and groups[0] in ["打开", "开启", "关掉", "关闭"]:
            action_word = groups[0]
        if len(groups) >= 3 and groups[2] and str(groups[2]).isdigit():
            temperature = int(groups[2])
        if len(groups) >= 4 and groups[3]:
            mode = groups[3]
        if len(groups) >= 1 and groups[0] and str(groups[0]).isdigit():
            temperature = int(groups[0])
        if len(groups) >= 2 and groups[1] in ["制冷", "制热", "除湿", "送风"]:
            mode = groups[1]

        if action_word in ["关掉", "关闭"]:
            return {"response": "好的，已帮您关闭空调。", "args": {"action": "关闭"}}
        if temperature is None:
            temperature = 26
        if mode is None:
            mode = "制冷"

        tool = self.executor.tools.get("adjust_ac")
        args = {"temperature": temperature, "mode": mode}
        if tool is None:
            return {"response": f"好的，已将空调调至{temperature}度{mode}模式。", "args": args}
        return {"response": tool.execute(args), "args": args}

    def _handle_curtain(self, text: str, match: re.Match) -> Dict:
        action_word = match.group(1)
        location = match.group(2) or "客厅"
        action = "打开" if action_word in ["打开", "开启"] else "关闭"

        tool = self.executor.tools.get("open_curtain")
        args = {"location": location, "action": action}
        if tool is None:
            return {"response": f"好的，已帮您{action}{location}的窗帘。", "args": args}
        return {"response": tool.execute(args), "args": args}

    def _handle_tv(self, text: str, match: re.Match) -> Dict:
        action = None
        channel = None

        if match.group(1) in ["打开", "开启", "关掉", "关闭"]:
            action = "打开" if match.group(1) in ["打开", "开启"] else "关闭"
        if match.lastindex and match.lastindex >= 2 and match.group(2) and match.group(2).isdigit():
            channel = int(match.group(2))
        if match.lastindex and match.lastindex >= 1 and match.group(1) and str(match.group(1)).isdigit():
            channel = int(match.group(1))

        tool = self.executor.tools.get("control_tv")
        args = {}
        if action:
            args["action"] = action
        if channel is not None:
            args["channel"] = channel
        if tool is None:
            if channel is not None:
                return {"response": f"好的，已帮您切换到第{channel}频道。", "args": args}
            if action == "关闭":
                return {"response": "好的，已帮您关闭电视。", "args": args}
            return {"response": "好的，已帮您打开电视。", "args": args}
        return {"response": tool.execute(args), "args": args}

    def _handle_music(self, text: str, match: re.Match) -> Dict:
        if match.group(1) in ["停止", "关闭"]:
            return {"response": "好的，已帮您关闭音乐。", "args": {"action": "关闭"}}

        content = match.group(2) if match.lastindex and match.lastindex >= 2 else ""
        content = (content or "").strip()

        args = {}
        if content in ["轻音乐", "儿歌", "戏曲", "广播", "新闻"]:
            args["genre"] = content
        elif content:
            args["song"] = content
        else:
            args["genre"] = "轻音乐"

        tool = self.executor.tools.get("play_music")
        if tool is None:
            if "song" in args:
                return {"response": f"好的，正在为您播放《{args['song']}》", "args": args}
            return {"response": f"好的，正在为您播放{args.get('genre','轻音乐')}。", "args": args}
        return {"response": tool.execute(args), "args": args}

    def _handle_blood_pressure(self, text: str, match: re.Match) -> Dict:
        """处理血压记录"""
        systolic = match.group(1)
        diastolic = match.group(2)

        self.db.add_health_record(
            record_type='blood_pressure',
            value=f'{systolic}/{diastolic}',
            unit='mmHg',
            notes=f'收缩压: {systolic}, 舒张压: {diastolic}'
        )

        # 简单的健康评估
        sys_val = int(systolic)
        dia_val = int(diastolic)

        if sys_val < 90 or dia_val < 60:
            status = "血压偏低，建议您多休息，保持营养均衡"
        elif sys_val > 140 or dia_val > 90:
            status = "血压偏高，建议您及时测量并注意休息"
        else:
            status = "血压正常，继续保持！"

        return {
            'response': f"好的爷爷/奶奶，我已经帮您记录了血压：{systolic}/{diastolic} mmHg\n{status}"
        }

    def _handle_blood_sugar(self, text: str, match: re.Match) -> Dict:
        """处理血糖记录"""
        value = match.group(1)

        self.db.add_health_record(
            record_type='blood_sugar',
            value=value,
            unit='mmol/L',
            notes='血糖测量'
        )

        # 简单的健康评估
        val = float(value)
        if val < 3.9:
            status = "血糖偏低，建议您适当补充糖分"
        elif val > 11.1:
            status = "血糖偏高，建议您注意饮食并咨询医生"
        else:
            status = "血糖在正常范围内，继续保持！"

        return {
            'response': f"好的爷爷/奶奶，我已经帮您记录了血糖：{value} mmol/L\n{status}"
        }

    def _handle_heart_rate(self, text: str, match: re.Match) -> Dict:
        """处理心率记录"""
        value = match.group(1)

        self.db.add_health_record(
            record_type='heart_rate',
            value=value,
            unit='bpm',
            notes='心率测量'
        )

        # 简单的健康评估
        val = int(value)
        if val < 60:
            status = "心率偏慢，如果您没有不适感则无需担心"
        elif val > 100:
            status = "心率偏快，建议您休息片刻再测量"
        else:
            status = "心率正常，继续保持！"

        return {
            'response': f"好的爷爷/奶奶，我已经帮您记录了心率：{value} 次/分\n{status}"
        }

    def _handle_query_health(self, text: str, match: re.Match) -> Dict:
        """处理健康记录查询"""
        # 确定查询类型
        record_type_map = {
            '血压': 'blood_pressure',
            '血糖': 'blood_sugar',
            '心率': 'heart_rate'
        }

        query_type = None
        for key, value in record_type_map.items():
            if key in text:
                query_type = value
                break

        records = self.db.get_recent_health_records(
            record_type=query_type or '',
            limit=5
        )

        if not records:
            return {
                'response': "爷爷/奶奶，您还没有记录过健康数据呢。我可以帮您记录血压、血糖和心率哦！"
            }

        # 格式化输出
        type_names = {
            'blood_pressure': '血压',
            'blood_sugar': '血糖',
            'heart_rate': '心率'
        }

        response_lines = ["爷爷/奶奶，这是您最近的健康记录：\n"]
        for record in records:
            type_name = type_names.get(record['record_type'], record['record_type'])
            response_lines.append(
                f"- {record['timestamp'][:19]}: {type_name} {record['value']} {record['unit']}"
            )

        return {'response': '\n'.join(response_lines)}

    def _handle_add_medication(self, text: str, match: re.Match) -> Dict:
        """处理添加用药提醒"""
        # 简单的解析（实际项目中需要更复杂的NLP）
        return {
            'response': "爷爷/奶奶，我可以帮您设置用药提醒。请告诉我：\n"
                       "1. 药品名称\n"
                       "2. 每次用量\n"
                       "3. 服用频率（每天几次）\n"
                       "4. 服用时间（比如：早上8点、中午12点）"
        }

    def _handle_list_medications(self, text: str, match: re.Match) -> Dict:
        """处理用药提醒列表"""
        medications = self.db.get_active_medications()

        if not medications:
            return {
                'response': "爷爷/奶奶，您还没有设置用药提醒呢。需要我帮您添加吗？"
            }

        response_lines = ["爷爷/奶奶，这是您当前的用药计划：\n"]
        for med in medications:
            response_lines.append(
                f"- {med['medicine_name']}: {med['dosage']}, "
                f"{med['frequency']}, {med['time_slot']}"
            )

        return {'response': '\n'.join(response_lines)}

    def _handle_add_emergency_contact(self, text: str, match: re.Match) -> Dict:
        """处理添加紧急联系人"""
        return {
            'response': "爷爷/奶奶，我可以帮您添加紧急联系人。请告诉我：\n"
                       "1. 联系人姓名\n"
                       "2. 电话号码\n"
                       "3. 与您的关系"
        }

    def _handle_list_emergency_contacts(self, text: str, match: re.Match) -> Dict:
        """处理紧急联系人列表"""
        contacts = self.db.get_emergency_contacts()

        if not contacts:
            return {
                'response': "爷爷/奶奶，您还没有设置紧急联系人呢。为了您的安全，建议您添加至少一个紧急联系人。"
            }

        response_lines = ["爷爷/奶奶，这是您的紧急联系人：\n"]
        for contact in contacts:
            response_lines.append(
                f"- {contact['name']} ({contact['relationship']}): {contact['phone']}"
            )

        return {'response': '\n'.join(response_lines)}

    def _handle_query_weather(self, text: str, match: re.Match) -> Dict:
        """处理天气查询（模拟）"""
        # 这里应该是实际的天气API调用，现在用模拟数据
        weather_data = {
            '晴天': '25°C，阳光明媚',
            '多云': '22°C，多云转阴',
            '雨天': '18°C，有小雨，注意带伞'
        }

        import random
        weather = random.choice(list(weather_data.values()))

        return {
            'response': f"爷爷/奶奶，今天{weather}。\n"
                       f"气温适宜，建议您适当外出活动，注意保暖哦！"
        }

    def _handle_greeting(self, text: str, match: re.Match) -> Dict:
        """处理问候"""
        greetings = [
            "爷爷/奶奶，您好！我是智护长伴，您的贴心小助手。有什么可以帮您的吗？",
            "您好呀！我一直在您身边，随时为您服务。",
            "爷爷/奶奶，我在呢！有什么需要帮忙的尽管说。"
        ]

        import random
        return {'response': random.choice(greetings)}


# 便捷函数：创建全局路由器实例
_router_instance = None

def get_tool_router() -> ToolRouter:
    """获取全局路由器实例"""
    global _router_instance
    if _router_instance is None:
        _router_instance = ToolRouter()
    return _router_instance
