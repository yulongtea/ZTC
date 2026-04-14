"""
健康管理工具
记录和查询健康数据
"""
from typing import Dict, Any
import sys
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from algorithm.tools.base import Tool


class WriteHealthDBTool(Tool):
    """健康数据写入工具"""

    @property
    def name(self) -> str:
        return "write_health_db"

    @property
    def description(self) -> str:
        return "记录老人的健康指标（血压、血糖、心率等）"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        执行健康数据写入

        Args:
            args: {'type': str, 'val': Any, 'unit': str(可选)}

        Returns:
            自然语言回复
        """
        from algorithm.agent.memory_db import get_database

        data_type = args.get('type')
        value = args.get('val')
        unit = args.get('unit', '')

        # 单位映射
        unit_map = {
            'blood_pressure': 'mmHg',
            'blood_sugar': 'mmol/L',
            'heart_rate': 'bpm'
        }

        if not unit:
            unit = unit_map.get(data_type, '')

        # 写入数据库
        try:
            db = get_database()
            db.add_health_record(
                record_type=data_type,
                value=str(value),
                unit=unit,
                notes=f'记录自语音输入'
            )

            # 中文类型名映射
            type_names = {
                'blood_pressure': '血压',
                'blood_sugar': '血糖',
                'heart_rate': '心率'
            }

            type_name = type_names.get(data_type, data_type)

            return f"好的爷爷/奶奶，我已经帮您把{type_name}记录在健康档案里了，您这两天要注意清淡饮食哦。"

        except Exception as e:
            print(f"[WriteHealthDBTool] Error: {e}")
            return "抱歉，记录健康数据时出现了问题，请稍后再试。"


class QueryHealthRecordsTool(Tool):
    """健康记录查询工具"""

    @property
    def name(self) -> str:
        return "query_health_records"

    @property
    def description(self) -> str:
        return "查询最近的健康记录"

    def execute(self, args: Dict[str, Any]) -> str:
        """
        查询健康记录

        Args:
            args: {'type': str(可选), 'limit': int(可选)}

        Returns:
            查询结果的自然语言描述
        """
        from algorithm.agent.memory_db import get_database

        record_type = args.get('type', '')
        limit = args.get('limit', 5)

        try:
            db = get_database()
            records = db.get_recent_health_records(
                record_type=record_type,
                limit=limit
            )

            if not records:
                return "爷爷/奶奶，您还没有记录过健康数据呢。我可以帮您记录血压、血糖和心率哦！"

            # 格式化输出
            type_names = {
                'blood_pressure': '血压',
                'blood_sugar': '血糖',
                'heart_rate': '心率'
            }

            response_lines = ["爷爷/奶奶，这是您最近的健康记录：\n"]
            for record in records:
                type_name = type_names.get(record['record_type'], record['record_type'])
                timestamp = record['timestamp'][:19]  # 只保留到秒
                response_lines.append(
                    f"- {timestamp}: {type_name} {record['value']} {record['unit']}"
                )

            return '\n'.join(response_lines)

        except Exception as e:
            print(f"[QueryHealthRecordsTool] Error: {e}")
            return "抱歉，查询健康记录时出现了问题，请稍后再试。"
