"""
Agent Pipeline - 主控智能体
实现三级路由：生死线(高危) > 行为关怀(中优) > 自然对话(常规)
"""
import time
from typing import Optional
import os
import uuid
from pathlib import Path
import sys

# 添加项目路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from algorithm.core.base_pipeline import EventConsumer
from algorithm.core.event_packet import EventPacket
from algorithm.agent.context_builder import ContextBuilder
from algorithm.agent.brain import get_brain
from algorithm.agent.memory_db import get_database
from algorithm.agent.tool_router import get_tool_router
from algorithm.tools import CompleteToolExecutor
from algorithm.embeddings.bge_onnx import BgeOnnxEmbedder
from algorithm.pipelines.kokoro_tts import KokoroTTS


class RuleEngine:
    """
    规则引擎
    处理高危事件，短路LLM直接执行预设规则
    """

    def execute(self, action: str, **kwargs) -> dict:
        """
        执行规则引擎响应

        Args:
            action: 动作类型（如 'fall_detected'）
            **kwargs: 其他参数

        Returns:
            响应字典 {'type': str, 'message': str, 'actions': list}
        """
        if action == 'fall_detected':
            return self._handle_fall_detection(**kwargs)
        elif action == 'emergency':
            return self._handle_emergency(**kwargs)
        else:
            return self._handle_unknown(action)

    def _handle_fall_detection(self, **kwargs) -> dict:
        """处理跌倒检测"""
        confidence = kwargs.get('confidence', 0.0)
        location = kwargs.get('location', '未知位置')

        return {
            'type': 'emergency_alert',
            'priority': 'critical',
            'message': '检测到跌倒！正在启动紧急求助程序...',
            'actions': [
                '播放警报声音',
                '倒计时10秒等待回应',
                '无回应则联系紧急联系人',
                '记录跌倒事件到数据库'
            ],
            'location': location,
            'confidence': confidence,
            'countdown_seconds': 10
        }

    def _handle_emergency(self, **kwargs) -> dict:
        """处理紧急情况"""
        reason = kwargs.get('reason', '未知原因')

        return {
            'type': 'emergency_alert',
            'priority': 'critical',
            'message': f'检测到紧急情况：{reason}',
            'actions': [
                '启动紧急响应程序',
                '联系紧急联系人'
            ]
        }

    def _handle_unknown(self, action: str) -> dict:
        """处理未知高危事件"""
        return {
            'type': 'emergency_alert',
            'priority': 'high',
            'message': f'检测到异常事件：{action}',
            'actions': [
                '记录事件到数据库',
                '通知监护人'
            ]
        }


class AgentPipeline(EventConsumer):
    """
    主控智能体Pipeline

    实现三级路由：
    - 路由0（生死线）：高危事件 → 规则引擎 → 短路LLM直接报警
    - 路由1（行为关怀）：久坐/喝水 → 隐式Prompt → Qwen生成关怀语
    - 路由2（自然对话）：语音输入 → RAG检索 → ContextBuilder → Qwen对话 → 工具调用
    """

    def __init__(self, event_bus, ui_queue=None, name="AgentPipeline"):
        super().__init__(event_bus, name)
        self.rule_engine = RuleEngine()
        self.context_builder = ContextBuilder()
        self.brain = None
        self.tool_executor = CompleteToolExecutor()
        self.tool_router = None
        self.db = None
        self.session_id = "default_session"
        self.ui_queue = ui_queue
        self.embedder = None
        self.tts = None
        self.static_audio_dir = Path(__file__).parent.parent / "aslive_api" / "static" / "generated_audio"

    def initialize(self):
        """初始化资源"""
        print(f"[{self.name}] Initializing...")

        # 初始化大脑
        self.brain = get_brain()
        print(f"[{self.name}] Brain initialized")

        self.tool_router = get_tool_router()

        # 初始化数据库
        self.db = get_database()
        print(f"[{self.name}] Database initialized")

        try:
            embedder = BgeOnnxEmbedder()
            if embedder.available():
                self.embedder = embedder
                print(f"[{self.name}] BGE embedder enabled")
            else:
                print(f"[{self.name}] BGE embedder disabled (model/tokenizer missing)")
        except Exception as e:
            print(f"[{self.name}] BGE embedder init failed: {e}")
            self.embedder = None

        try:
            tts = KokoroTTS()
            if tts.available():
                self.tts = tts
                self.static_audio_dir.mkdir(parents=True, exist_ok=True)
                print(f"[{self.name}] TTS enabled")
            else:
                print(f"[{self.name}] TTS disabled (model missing)")
        except Exception as e:
            print(f"[{self.name}] TTS init failed: {e}")
            self.tts = None

        print(f"[{self.name}] Initialization complete")

    def _emit_ui_event(self, payload: dict):
        if self.ui_queue is None:
            return
        try:
            self.ui_queue.put(payload)
        except Exception:
            pass

    def _maybe_tts(self, text: str) -> Optional[str]:
        return None

    def handle_event(self, event: EventPacket):
        """
        处理事件（三级路由）

        Args:
            event: 事件包
        """
        try:
            # 路由0：高危事件（生死线）
            if event.priority == 'high' and event.data.get('action') in ['fall_detected', 'emergency']:
                return self._handle_critical_event(event)

            # 路由1：行为关怀事件（中等优先级）
            elif event.type == 'video_event' and event.priority == 'low':
                return self._handle_care_event(event)

            # 路由2：自然对话事件
            elif event.type == 'speech_text' and event.data.get('is_final'):
                return self._handle_conversation(event)

            else:
                print(f"[{self.name}] Ignoring event: {event}")

        except Exception as e:
            print(f"[{self.name}] Error handling event: {e}")

    def _handle_critical_event(self, event: EventPacket):
        """
        路由0：高危事件处理 - 短路LLM直接执行规则

        Args:
            event: 危急事件包
        """
        print(f"[{self.name}] CRITICAL EVENT: {event.data}")

        action = event.data.get('action')
        response = self.rule_engine.execute(action, **event.data)

        audio_url = self._maybe_tts(response.get("message", ""))
        self._emit_ui_event({
            'type': 'emergency_alert',
            'data': {**response, 'audio_url': audio_url}
        })

        # 记录到数据库
        if self.db:
            self.db.add_emergency_event(
                event_type=action,
                details=str(event.data)
            )

        print(f"[{self.name}] Emergency response executed")

    def _handle_care_event(self, event: EventPacket):
        """
        路由1：行为关怀事件 - 隐式Prompt生成关怀语

        Args:
            event: 关怀事件包
        """
        print(f"[{self.name}] CARE EVENT: {event.data}")

        action = event.data.get('action')
        duration = event.data.get('duration_minutes', 0)

        # 构建隐式提示
        if action == 'sitting_too_long':
            situation = f"摄像头检测到老人已连续静坐超过{duration}分钟"
            prompt = self.context_builder.build_care_prompt(situation)

            # 生成关怀语
            response_text = self.brain.respond([
                {"role": "system", "content": self.context_builder.system_prompt},
                {"role": "user", "content": prompt}
            ])
            if not isinstance(response_text, str):
                response_text = "".join(list(response_text))

            audio_url = self._maybe_tts(response_text)
            self._emit_ui_event({
                'type': 'care_reminder',
                'data': {
                    'action': action,
                    'duration_minutes': duration,
                    'message': response_text,
                    'audio_url': audio_url
                }
            })

            print(f"[{self.name}] Care reminder sent: {response_text}")

        elif action == 'need_drink':
            situation = "摄像头检测到老人可能需要喝水（手腕靠近面部）"
            prompt = self.context_builder.build_care_prompt(situation)

            response_text = self.brain.respond([
                {"role": "system", "content": self.context_builder.system_prompt},
                {"role": "user", "content": prompt}
            ])
            if not isinstance(response_text, str):
                response_text = "".join(list(response_text))

            audio_url = self._maybe_tts(response_text)
            self._emit_ui_event({
                'type': 'care_reminder',
                'data': {
                    'action': action,
                    'message': response_text,
                    'audio_url': audio_url
                }
            })

    def _handle_conversation(self, event: EventPacket):
        """
        路由2：自然对话 - RAG + ContextBuilder + Tool Calling

        Args:
            event: 语音转写事件包
        """
        user_text = event.data.get('text', '')
        print(f"[{self.name}] CONVERSATION: {user_text}")

        tool_shortcut = None
        if self.tool_router is not None:
            try:
                tool_shortcut = self.tool_router.route(user_text)
            except Exception:
                tool_shortcut = None

        # 保存用户消息
        if self.db:
            embedding = None
            if self.embedder is not None:
                try:
                    embedding = self.embedder.embed(user_text)
                except Exception:
                    embedding = None
            self.db.add_conversation('user', user_text, self.session_id, embedding=embedding)

        if tool_shortcut:
            tool_name = tool_shortcut.get("tool")
            args = tool_shortcut.get("args") or {}
            final_response = tool_shortcut.get("response", "")

            if tool_name in self.tool_executor.tools:
                try:
                    final_response = self.tool_executor.tools[tool_name].execute(args)
                except Exception:
                    pass

            tool_info = {"tool": tool_name, "args": args}

            self._emit_ui_event({
                'type': 'tool_executed',
                'data': {
                    'tool': tool_info['tool'],
                    'args': tool_info['args']
                }
            })

            if self.db:
                embedding = None
                if self.embedder is not None:
                    try:
                        embedding = self.embedder.embed(final_response)
                    except Exception:
                        embedding = None
                self.db.add_conversation('assistant', final_response, self.session_id, embedding=embedding)

            audio_url = self._maybe_tts(final_response)
            self._emit_ui_event({
                'type': 'conversation',
                'data': {
                    'user_input': user_text,
                    'response': final_response,
                    'tool_used': tool_info['tool'],
                    'audio_url': audio_url
                }
            })
            return

        # RAG检索
        retrieved_memories = []
        if self.db and self.embedder is not None and hasattr(self.db, 'search_similar'):
            try:
                query_emb = self.embedder.embed(user_text)
                hits = self.db.search_similar(query_emb, top_k=3)
                retrieved_memories = [
                    f"- {h.get('content','')} (时间:{h.get('timestamp','')})"
                    for h in hits
                    if h.get('content')
                ]
            except:
                pass  # 如果没有向量索引，跳过RAG

        # 构建上下文
        prompt = self.context_builder.build_conversation_prompt(
            user_input=user_text,
            retrieved_memories=retrieved_memories if retrieved_memories else None
        )

        # LLM生成
        response_text = self.brain.respond([
            {"role": "system", "content": self.context_builder.system_prompt},
            {"role": "user", "content": prompt}
        ])
        if not isinstance(response_text, str):
            response_text = "".join(list(response_text))

        # 工具调用拦截
        final_response = response_text
        tool_info = None

        if self.tool_executor.has_tool_call(response_text):
            tool_info = self.tool_executor.extract_tool_info(response_text)
            final_response = self.tool_executor.execute(response_text)

            if tool_info:
                self._emit_ui_event({
                    'type': 'tool_executed',
                    'data': {
                        'tool': tool_info['tool'],
                        'args': tool_info['args']
                    }
                })

        # 保存助手回复
        if self.db:
            embedding = None
            if self.embedder is not None:
                try:
                    embedding = self.embedder.embed(final_response)
                except Exception:
                    embedding = None
            self.db.add_conversation('assistant', final_response, self.session_id, embedding=embedding)

        audio_url = self._maybe_tts(final_response)
        self._emit_ui_event({
            'type': 'conversation',
            'data': {
                'user_input': user_text,
                'response': final_response,
                'tool_used': tool_info['tool'] if tool_info else None,
                'audio_url': audio_url
            }
        })

        print(f"[{self.name}] Response: {final_response}")

    def cleanup(self):
        """清理资源"""
        if self.db:
            self.db.close()
        print(f"[{self.name}] Cleanup complete")
