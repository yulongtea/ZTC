"""
Qwen主控大脑模块
负责加载Qwen3-0.6B模型并实现对话逻辑
"""
import os
from glob import glob
import re
from typing import List, Dict, Optional, Generator

# 尝试导入llama_cpp，如果没有安装则使用模拟模式
try:
    from llama_cpp import Llama
    LLM_AVAILABLE = True
except ImportError:
    try:
        from llama_cpp_python import Llama
        LLM_AVAILABLE = True
    except ImportError:
        LLM_AVAILABLE = False
        print("Warning: llama_cpp not installed, using mock mode")

from .memory_db import get_database


class QwenBrain:
    """Qwen模型大脑，处理自然语言理解和生成"""

    def __init__(self, model_path: str = "models/qwen3-0.6b-instruct-q4_k_m.gguf"):
        """
        初始化Qwen大脑

        Args:
            model_path: GGUF模型文件路径
        """
        self.model_path = self._resolve_model_path(model_path)
        self.model = None
        self.db = get_database()
        self.mock_mode = not LLM_AVAILABLE

        # 系统提示词
        self.system_prompt = """你是"智护长伴"，一个专为老年人设计的康养智能助手。你的特点是：

1. **温暖亲切**：用长辈听得懂的话语交流，称呼用户为"爷爷"或"奶奶"
2. **耐心细致**：回复简洁明了，避免复杂术语
3. **关怀备至**：主动关心用户的健康和生活状况
4. **专业可靠**：在健康、用药等方面提供准确建议

你的主要功能包括：
- 健康管理：记录血压、血糖、心率等健康数据
- 用药提醒：提醒按时服药，记录用药情况
- 生活协助：提供天气、新闻等实用信息
- 紧急救助：在危险情况下联系紧急联系人
- 陪伴聊天：进行温暖的多轮对话

请始终以老年人的需求为中心，用爱心和耐心为他们服务。"""

        if not self.mock_mode:
            self._load_model()
        else:
            print("Running in mock mode (no LLM available)")

    def _resolve_model_path(self, model_path: str) -> str:
        # 获取项目根目录（algorithm目录的父目录）
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        candidates = [
            model_path,
            os.path.join(project_root, "models/qwen3-0.6b-q4_k_m.gguf"),
            os.path.join(project_root, "models/qwen3-0.6b-instruct-q4_k_m.gguf"),
            "models/qwen3-0.6b-q4_k_m.gguf",
            "models/qwen3-0.6b-instruct-q4_k_m.gguf",
        ]

        # 首先检查精确路径
        for path in candidates:
            if path and os.path.exists(path):
                print(f"Found Qwen model: {path}")
                return path

        # 使用glob搜索所有qwen模型
        search_patterns = [
            os.path.join(project_root, "models/qwen*.gguf"),
            "models/qwen*.gguf",
            "../models/qwen*.gguf"
        ]

        for pattern in search_patterns:
            qwen_candidates = sorted(glob(pattern))
            if qwen_candidates:
                print(f"Found Qwen model via search: {qwen_candidates[0]}")
                return qwen_candidates[0]

        # 如果都找不到，返回默认路径
        print(f"Warning: Qwen model not found, using default path: {model_path}")
        return model_path

    def _load_model(self):
        """加载Qwen模型"""
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                f"模型文件不存在: {self.model_path}\n"
                f"请先下载qwen3-0.6b-instruct模型并转换为GGUF格式"
            )

        print(f"正在加载模型: {self.model_path}")
        self.model = Llama(
            model_path=self.model_path,
            n_ctx=2048,  # 上下文窗口大小
            n_threads=4,  # CPU线程数
            n_gpu_layers=-1,  # 尝试使用GPU加速（如果可用）
            verbose=False
        )
        print("模型加载完成！")

    def chat(self, user_input: str, session_id: str = "default",
             stream: bool = False) -> str | Generator[str, None, None]:
        """
        与用户对话

        Args:
            user_input: 用户输入
            session_id: 会话ID
            stream: 是否使用流式输出

        Returns:
            助手回复
        """
        if self.mock_mode:
            # 模拟模式：返回固定回复
            return self._mock_response(user_input)

        # 获取对话历史
        history = self._get_conversation_history(session_id)

        # 构建消息列表
        messages = [
            {"role": "system", "content": self.system_prompt},
            *history,
            {"role": "user", "content": user_input}
        ]

        # 调用模型生成回复
        if stream:
            return self._stream_chat(messages)
        else:
            return self._generate_response(messages)

    def respond(self, messages: List[Dict], stream: bool = False) -> str | Generator[str, None, None]:
        if self.mock_mode:
            last = messages[-1]["content"] if messages else ""
            return self._mock_response(last)
        if stream:
            return self._stream_chat(messages)
        return self._generate_response(messages)

    def _clean_output(self, text: str) -> str:
        if not text:
            return ""
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
        if "<think>" in cleaned and "</think>" not in cleaned:
            cleaned = cleaned.split("<think>", 1)[0]
        cleaned = re.sub(r"[\U0001F300-\U0001FAFF]", "", cleaned)
        return cleaned.strip()

    def _generate_response(self, messages: List[Dict]) -> str:
        """生成回复（非流式）"""
        response = self.model.create_chat_completion(
            messages=messages,
            max_tokens=512,
            temperature=0.8,
            top_p=0.95,
            stop=["<|im_end|>", "<|endoftext|>"]
        )

        reply = response['choices'][0]['message']['content']
        return self._clean_output(reply)

    def _stream_chat(self, messages: List[Dict]) -> Generator[str, None, None]:
        """流式生成回复"""
        stream = self.model.create_chat_completion(
            messages=messages,
            max_tokens=512,
            temperature=0.8,
            top_p=0.95,
            stream=True,
            stop=["<|im_end|>", "<|endoftext|>"]
        )

        for chunk in stream:
            if 'content' in chunk['choices'][0]['delta']:
                yield chunk['choices'][0]['delta']['content']

    def _get_conversation_history(self, session_id: str,
                                  max_turns: int = 5) -> List[Dict]:
        """获取对话历史"""
        conversations = self.db.get_recent_conversations(session_id, limit=max_turns * 2)

        # 转换为消息格式（需要反转顺序）
        messages = []
        for conv in reversed(conversations):
            messages.append({
                "role": conv['role'],
                "content": conv['content']
            })

        return messages

    def extract_health_data(self, text: str) -> Optional[Dict]:
        """
        从用户输入中提取健康数据

        Args:
            text: 用户输入文本

        Returns:
            提取的健康数据字典，如果未找到则返回None
        """
        # 简单的规则提取（实际项目中可以使用更复杂的NLP）
        import re

        # 血压模式：收缩压/舒张压 mmHg
        blood_pressure = re.search(r'(\d{2,3})/(\d{2,3})\s*(mmHg)?', text)
        if blood_pressure:
            return {
                'type': 'blood_pressure',
                'systolic': blood_pressure.group(1),
                'diastolic': blood_pressure.group(2),
                'unit': 'mmHg'
            }

        # 血糖模式：数字 mmol/L
        blood_sugar = re.search(r'(\d+\.?\d*)\s*(mmol/L)?', text)
        if '血糖' in text and blood_sugar:
            return {
                'type': 'blood_sugar',
                'value': blood_sugar.group(1),
                'unit': 'mmol/L'
            }

        # 心率模式：数字 bpm
        heart_rate = re.search(r'(\d{2,3})\s*(bpm|次/分)?', text)
        if '心率' in text or '心跳' in text:
            if heart_rate:
                return {
                    'type': 'heart_rate',
                    'value': heart_rate.group(1),
                    'unit': 'bpm'
                }

        return None

    def detect_emergency(self, text: str) -> bool:
        """
        检测是否为紧急情况

        Args:
            text: 用户输入文本

        Returns:
            是否为紧急情况
        """
        emergency_keywords = [
            '救命', '紧急', '不舒服', '疼', '摔倒', '晕',
            '难受', '急救', '报警', '120', '心脏病', '中风'
        ]

        text_lower = text.lower()
        return any(keyword in text_lower for keyword in emergency_keywords)

    def generate_emergency_response(self) -> str:
        """生成紧急情况回复"""
        contacts = self.db.get_emergency_contacts()

        if contacts:
            contact_info = "\n".join([
                f"- {c['name']} ({c['relationship']}): {c['phone']}"
                for c in contacts[:3]
            ])
            return (
                "爷爷/奶奶，我检测到您可能遇到了紧急情况！\n\n"
                f"我已经为您准备好了紧急联系人：\n{contact_info}\n\n"
                "请您保持冷静，我正在尝试联系您的家人。"
            )
        else:
            return (
                "爷爷/奶奶，我检测到您可能遇到了紧急情况！\n\n"
                "建议您立即拨打120急救电话，或联系您的家人。\n"
                "如果您还没有设置紧急联系人，我可以帮您添加。"
            )

    def _mock_response(self, user_input: str) -> str:
        """模拟模式下的回复"""
        # 简单的关键词匹配回复
        if any(word in user_input for word in ['你好', '您好', '在吗']):
            return "爷爷/奶奶，您好！我是智护长伴，有什么可以帮您的吗？"
        elif any(word in user_input for word in ['天气']):
            return "今天天气晴朗，气温适宜，建议您适当外出活动哦！"
        elif any(word in user_input for word in ['谢谢', '感谢']):
            return "不客气，爷爷/奶奶！这是我应该做的。"
        elif any(word in user_input for word in ['再见', '拜拜']):
            return "再见爷爷/奶奶，祝您身体健康！"
        else:
            return "我明白了，让我来帮您处理这个问题。"


# 便捷函数：创建全局大脑实例
_brain_instance = None

def get_brain() -> QwenBrain:
    """获取全局大脑实例"""
    global _brain_instance
    if _brain_instance is None:
        _brain_instance = QwenBrain()
    return _brain_instance
