"""
工具执行器
负责解析LLM输出中的工具调用标签并执行相应工具
"""
import re
import json
import ast
from typing import Dict, Optional
from .base import Tool


class ToolExecutor:
    """
    工具执行器

    功能：
    1. 维护工具注册表
    2. 解析LLM输出中的<tool:xxx, args:{...}>标签
    3. 调用相应工具并返回结果
    4. 移除工具标签，返回纯净的回复文本
    """

    # 工具调用正则表达式
    TOOL_PATTERN = re.compile(r'<tool:(\w+),\s*args:(\{.*?\})>', re.DOTALL)

    def __init__(self):
        """初始化工具执行器"""
        self.tools: Dict[str, Tool] = {}
        self._register_default_tools()

    def register_tool(self, tool: Tool):
        """
        注册工具

        Args:
            tool: Tool实例
        """
        self.tools[tool.name] = tool
        print(f"[ToolExecutor] Registered tool: {tool.name}")

    def _register_default_tools(self):
        """注册默认工具（子类可重写）"""
        pass

    def execute(self, llm_output: str) -> str:
        """
        解析并执行工具调用

        Args:
            llm_output: LLM原始输出（可能包含工具调用标签）

        Returns:
            str: 处理后的回复文本
        """
        match = self.TOOL_PATTERN.search(llm_output)

        if not match:
            # 没有工具调用，直接返回原文本
            return llm_output

        tool_name = match.group(1)
        args_json = match.group(2)

        # 检查工具是否存在
        if tool_name not in self.tools:
            print(f"[ToolExecutor] Unknown tool: {tool_name}")
            # 移除标签并返回原文本
            return self._remove_tool_tag(llm_output)

        try:
            args = self._parse_args(args_json)
        except Exception as e:
            print(f"[ToolExecutor] Args parse error: {e}")
            return self._remove_tool_tag(llm_output)

        try:
            tool = self.tools[tool_name]
            if not tool.validate_args(args):
                print(f"[ToolExecutor] Invalid args for {tool_name}: {args}")
                return self._remove_tool_tag(llm_output)

            tool_response = tool.execute(args)
            clean_response = self._remove_tool_tag(llm_output).strip()
            return f"{clean_response}\n{tool_response}"
        except Exception as e:
            print(f"[ToolExecutor] Tool execution error: {e}")
            return self._remove_tool_tag(llm_output)

    def _remove_tool_tag(self, text: str) -> str:
        """移除工具调用标签"""
        return self.TOOL_PATTERN.sub('', text).strip()

    def has_tool_call(self, llm_output: str) -> bool:
        """检查LLM输出是否包含工具调用"""
        return self.TOOL_PATTERN.search(llm_output) is not None

    def extract_tool_info(self, llm_output: str) -> Optional[Dict]:
        """
        提取工具调用信息（不执行）

        Args:
            llm_output: LLM输出

        Returns:
            {'tool': str, 'args': Dict} 或 None
        """
        match = self.TOOL_PATTERN.search(llm_output)
        if match:
            try:
                return {
                    'tool': match.group(1),
                    'args': self._parse_args(match.group(2))
                }
            except Exception:
                pass
        return None

    def _parse_args(self, args_text: str) -> Dict:
        try:
            return json.loads(args_text)
        except Exception:
            val = ast.literal_eval(args_text)
            if isinstance(val, dict):
                return val
            raise ValueError("args is not a dict")
