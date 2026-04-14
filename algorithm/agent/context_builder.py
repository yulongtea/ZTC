"""
动态上下文注入器
根据事件总线状态和RAG检索结果组装富文本Prompt
"""
import yaml
from pathlib import Path
from typing import List, Dict, Optional, Any


class ContextBuilder:
    """
    上下文构建器

    功能：
    1. 加载System Prompt和Few-Shot示例
    2. 融合视觉感知信息
    3. 融合RAG检索结果
    4. 组装最终的messages给QwenBrain
    """

    def __init__(self, prompt_config_path: Optional[str] = None):
        """
        初始化上下文构建器

        Args:
            prompt_config_path: Prompt配置文件路径（默认使用系统路径）
        """
        if prompt_config_path is None:
            # 默认配置路径
            prompt_config_path = Path(__file__).parent.parent / "prompts" / "system_prompt.yaml"

        self.system_prompt = ""
        self.few_shot_examples = ""
        self._load_prompts(prompt_config_path)

        # 上下文缓存
        self._visual_context_cache = None
        self._rag_context_cache = None

    def _load_prompts(self, config_path: str):
        """加载Prompt配置"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)

            self.system_prompt = config.get('system_prompt', '')
            self.few_shot_examples = config.get('few_shot_examples', '')

            print(f"[ContextBuilder] Loaded prompts from {config_path}")

        except FileNotFoundError:
            print(f"[ContextBuilder] Warning: Config file not found: {config_path}")
            # 使用默认Prompt
            self._load_default_prompts()
        except Exception as e:
            print(f"[ContextBuilder] Error loading prompts: {e}")
            self._load_default_prompts()

    def _load_default_prompts(self):
        """加载默认Prompt"""
        self.system_prompt = """你是"智护长伴"，一个专为老年人设计的康养智能助手。"""
        self.few_shot_examples = ""

    def build(
        self,
        user_input: str,
        retrieved_memories: Optional[List[str]] = None,
        visual_context: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> List[Dict[str, str]]:
        """
        构建完整的messages给QwenBrain

        Args:
            user_input: 用户输入
            retrieved_memories: RAG检索到的记忆列表
            visual_context: 视觉感知信息（如"检测到久坐60分钟"）
            conversation_history: 对话历史（可选，用于多轮对话）

        Returns:
            messages列表，格式：[{"role": "...", "content": "..."}]
        """
        messages = []

        # 1. System Prompt
        messages.append({
            "role": "system",
            "content": self.system_prompt
        })

        # 2. 对话历史（如果有）
        if conversation_history:
            messages.extend(conversation_history)

        # 3. 构建用户消息（富文本）
        user_content_parts = []

        # 视觉感知信息
        if visual_context:
            user_content_parts.append(f"[系统感知]: {visual_context}")

        # RAG检索结果
        if retrieved_memories:
            user_content_parts.append("[记忆检索]:")
            user_content_parts.extend(retrieved_memories)

        # Few-Shot示例
        if self.few_shot_examples:
            user_content_parts.append(self.few_shot_examples)

        # 用户输入
        user_content_parts.append(f"[用户输入]: {user_input}")

        # 组装用户消息
        messages.append({
            "role": "user",
            "content": "\n\n".join(user_content_parts)
        })

        return messages

    def build_care_prompt(self, situation: str) -> str:
        """
        构建主动关怀Prompt（用于行为关怀事件）

        Args:
            situation: 情况描述（如"检测到老人已连续静坐超过60分钟"）

        Returns:
            富文本Prompt
        """
        context_parts = [
            self.system_prompt,
            f"[系统内部环境感知]: {situation}",
            "[用户输入]: (空)",
            "[任务指令]: 请主动发起对话，用关切的语气提醒老人。"
        ]

        return "\n\n".join(context_parts)

    def build_conversation_prompt(
        self,
        user_input: str,
        retrieved_memories: Optional[List[str]] = None
    ) -> str:
        """
        构建普通对话Prompt（用于自然对话事件）

        Args:
            user_input: 用户输入
            retrieved_memories: RAG检索到的记忆

        Returns:
            富文本Prompt
        """
        context_parts = [
            self.system_prompt,
        ]

        # RAG检索结果
        if retrieved_memories:
            context_parts.append("[记忆检索]:")
            context_parts.extend(retrieved_memories)

        # Few-Shot示例
        context_parts.append(self.few_shot_examples)

        # 用户输入
        context_parts.append(f"[用户输入]: {user_input}")

        return "\n\n".join(context_parts)

    def update_visual_context(self, context: Optional[str]):
        """更新视觉上下文缓存"""
        self._visual_context_cache = context

    def update_rag_context(self, memories: Optional[List[str]]):
        """更新RAG上下文缓存"""
        self._rag_context_cache = memories

    def get_cached_context(self) -> Dict[str, Any]:
        """获取缓存的上下文"""
        return {
            'visual': self._visual_context_cache,
            'rag': self._rag_context_cache
        }

    def clear_cache(self):
        """清空上下文缓存"""
        self._visual_context_cache = None
        self._rag_context_cache = None
