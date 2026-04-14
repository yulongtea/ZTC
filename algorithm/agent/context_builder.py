"""
动态上下文注入器 v2.3
根据事件类型、RAG 检索结果组装精准 Prompt，匹配三级路由架构。
"""
import yaml
from pathlib import Path
from typing import List, Dict, Optional, Any
import time


class ContextBuilder:
    """
    上下文构建器

    职责：
    1. 加载 system_prompt / few_shot_examples / care_prompt_template
    2. 根据路由类型组装不同的 Prompt
       - 关怀路由：使用 care_prompt_template
       - 对话路由：system_prompt + few_shot + RAG + 用户输入
    """

    def __init__(self, prompt_config_path: Optional[str] = None):
        if prompt_config_path is None:
            prompt_config_path = Path(__file__).parent.parent / "prompts" / "system_prompt.yaml"

        self.system_prompt = ""
        self.few_shot_examples = ""
        self.care_prompt_template = ""

        # 当前时间上下文
        self._time_context = ""

        self._load_prompts(prompt_config_path)

    def _load_prompts(self, config_path):
        """加载 Prompt 配置"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)

            self.system_prompt = (config.get('system_prompt') or '').strip()
            self.few_shot_examples = (config.get('few_shot_examples') or '').strip()
            self.care_prompt_template = (config.get('care_prompt_template') or '').strip()

            print(f"[ContextBuilder] Loaded prompts from {config_path}")

        except FileNotFoundError:
            print(f"[ContextBuilder] Warning: {config_path} not found, using defaults")
            self._load_defaults()
        except Exception as e:
            print(f"[ContextBuilder] Error loading prompts: {e}")
            self._load_defaults()

    def _load_defaults(self):
        self.system_prompt = '你是"智护长伴"，一个专为老人设计的看护助手。称呼用户"爷爷"或"奶奶"，语气温和简短。'
        self.few_shot_examples = ""
        self.care_prompt_template = "检测到：{situation}\n请用温和的语气提醒老人。"

    def _get_time_context(self) -> str:
        """生成当前时间描述，注入到 prompt 中让模型知道当前时段"""
        now = time.localtime()
        hour = now.tm_hour
        if 5 <= hour < 9:
            period = "早上"
        elif 9 <= hour < 12:
            period = "上午"
        elif 12 <= hour < 14:
            period = "中午"
        elif 14 <= hour < 18:
            period = "下午"
        elif 18 <= hour < 22:
            period = "晚上"
        else:
            period = "深夜"
        return f"当前时间：{period}{hour}点{now.tm_min}分"

    # ===================================
    # 关怀路由 Prompt
    # ===================================
    def build_care_prompt(self, situation: str) -> str:
        """
        构建关怀路由 Prompt（路由1：久坐/喝水提醒）

        Args:
            situation: 系统检测到的情况描述

        Returns:
            完整的 prompt
        """
        template = self.care_prompt_template or "检测到：{situation}\n请用温和的语气提醒老人。"
        return template.format(situation=situation)

    # ===================================
    # 对话路由 Prompt
    # ===================================
    def build_conversation_prompt(
        self,
        user_input: str,
        retrieved_memories: Optional[List[str]] = None
    ) -> str:
        """
        构建对话路由 Prompt（路由2：自然对话）

        Args:
            user_input: 用户语音输入的文本
            retrieved_memories: RAG 检索到的相关记忆

        Returns:
            完整的 prompt，包含 system + few_shot + RAG + 时间 + 用户输入
        """
        parts = [self.system_prompt, ""]

        # 时间上下文
        time_ctx = self._get_time_context()
        if time_ctx:
            parts.append(time_ctx)

        # RAG 检索结果
        if retrieved_memories:
            parts.append("[相关记忆]")
            parts.extend(retrieved_memories)

        # Few-shot 示例
        if self.few_shot_examples:
            parts.append(self.few_shot_examples)

        # 用户输入
        parts.append(f"用户说：{user_input}")

        return "\n".join(parts)

    # ===================================
    # 通用构建（保留兼容）
    # ===================================
    def build(
        self,
        user_input: str,
        retrieved_memories: Optional[List[str]] = None,
        visual_context: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> List[Dict[str, str]]:
        """
        构建 messages 列表给 QwenBrain（保留兼容接口）
        """
        messages = []

        # System Prompt
        messages.append({"role": "system", "content": self.system_prompt})

        # 对话历史
        if conversation_history:
            messages.extend(conversation_history)

        # 用户消息
        user_parts = []

        if visual_context:
            user_parts.append(f"[感知]: {visual_context}")

        if retrieved_memories:
            user_parts.append("[记忆]:")
            user_parts.extend(retrieved_memories)

        if self.few_shot_examples:
            user_parts.append(self.few_shot_examples)

        user_parts.append(f"用户说：{user_input}")

        messages.append({"role": "user", "content": "\n".join(user_parts)})

        return messages
