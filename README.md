# 智护长伴 - 端侧康养智能体

## 项目简介

"智护长伴"是一款专为老年人设计的健康管理智能助手，基于端侧AI技术实现低资源消耗的本地化智能服务。

### 核心功能

- **🩺 健康管理**：记录血压、血糖、心率等健康数据，提供健康建议
- **💊 用药提醒**：智能提醒按时服药，避免漏服或重复服用
- **🌤️ 生活服务**：提供天气预报、新闻资讯等实用信息
- **🆘 紧急救助**：一键联系紧急联系人，快速获取帮助
- **💬 智能对话**：温暖亲切的多轮对话，陪伴老人聊天解闷
- **⚠️ 跌倒检测**：基于视觉AI的实时跌倒检测，自动报警

### 技术特点

- **低资源消耗**：可在6 TOPS算力、4GB内存设备上运行
- **隐私保护**：所有数据本地处理，不上传云端
- **实时响应**：毫秒级语音识别和回复生成
- **易于部署**：支持Docker容器化部署

### v2.0 新特性 ⭐

- **🎯 事件驱动架构（EDA）**：基于Event Bus的完全解耦设计
- **🔀 三级路由机制**：
  - 路由0（生死线）：跌倒检测 → 规则引擎 → 直接报警
  - 路由1（行为关怀）：久坐/喝水 → 隐式Prompt → 主动关怀
  - 路由2（自然对话）：语音输入 → RAG检索 → 智能对话
- **🧩 插件式工具系统**：工具独立开发，动态注册
- **📝 Prompt工程外部化**：YAML配置，热修改
- **🏠 智能家居模拟**：灯光/空调/窗帘等控制（仅前端展示）
- **👴 适老化设计**：大字体、高对比度、简洁操作

## 项目结构 (v2.0 事件驱动架构)

```
elderly-care-agent/
├── algorithm/                 # 核心算法代码
│   ├── main.py               # 【比赛要求】主入口文件，包含run()函数
│   ├── core/                 # ⭐ 核心模块（事件总线）
│   │   ├── event_bus.py      # 事件总线实现
│   │   ├── event_packet.py   # 事件包定义
│   │   └── base_pipeline.py  # Pipeline基类
│   ├── producers/            # ⭐ 事件生产者
│   │   ├── video_pipeline.py # 视觉感知流水线
│   │   └── audio_pipeline.py # 语音交互流水线
│   ├── consumers/            # ⭐ 事件消费者
│   │   └── agent_pipeline.py # 主控智能体（三级路由）
│   ├── agent/                # 智能体核心
│   │   ├── brain.py          # AI大脑（Qwen模型）
│   │   ├── context_builder.py # ⭐ 动态上下文注入器
│   │   ├── tool_router.py    # 工具路由器
│   │   └── memory_db.py      # 记忆数据库
│   ├── tools/                # ⭐ 工具系统（插件式）
│   │   ├── base.py           # 工具基类
│   │   ├── executor.py       # 工具执行器
│   │   ├── health_tools.py   # 健康管理工具
│   │   ├── reminder_tools.py # 提醒工具
│   │   └── hardware_tools.py # 硬件控制工具
│   ├── prompts/              # ⭐ Prompt配置（外部化）
│   │   └── system_prompt.yaml # 系统提示词
│   ├── pipelines/            # AI流水线（保留兼容）
│   │   ├── video_worker.py   # 视频处理（跌倒检测）
│   │   └── audio_worker.py   # 音频处理（ASR/TTS）
│   └── aslive_api/           # Web API服务
│       ├── server.py         # FastAPI服务器
│       └── static/           # 前端静态文件（适老化重构）
│           ├── index.html    # 主页面
│           ├── styles.css    # 适老化样式
│           └── app.js        # 交互逻辑
├── data/                     # 数据目录
│   ├── elderly_care.db       # SQLite数据库
│   └── index.bin             # 向量索引
├── models/                   # 模型目录
│   ├── qwen3-0.6b-q4_k_m.gguf                   # 主控大脑
│   ├── yolov8n-pose.onnx                       # 跌倒检测
│   ├── sensevoice-small-onnx-quant/            # 语音识别(SenseVoice)
│   ├── Kokoro-82M-v1.0-ONNX/                   # 语音合成
│   └── bge-small-zh-v1.5/                      # 向量模型
├── docs/                     # ⭐ 文档目录（新增）
│   ├── plans/               # 设计文档
│   ├── REFACTORING_SUMMARY.md # 重构总结
│   └── EVENT_ARCHITECTURE_GUIDE.md # 架构指南
├── requirements.txt         # Python依赖
├── Dockerfile              # Docker配置
└── README.md              # 项目说明
```

## 快速开始

### 1. 环境准备

确保已安装：
- Python 3.8+
- Conda（推荐）

### 2. 创建虚拟环境

```bash
conda create -n ZTC_py_base python=3.10
conda activate ZTC_py_base
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

如果遇到编译问题，可以使用conda安装：

```bash
conda install -c conda-forge llama-cpp-python hnswlib
```

### 4. 准备模型

将以下模型文件放入 `models/` 目录：

1. **qwen3-0.6b-q4_k_m.gguf** (~480MB)
   - 下载地址：https://huggingface.co/models
   - 搜索：Qwen3-0.6B-Instruct-GGUF
   - 转换为GGUF格式并INT4量化

2. **yolov8n-pose.onnx** (~13MB)
   - 下载地址：https://github.com/ultralytics/ultralytics
   - 导出为ONNX格式

3. **sensevoice-small-onnx-quant/** (~240MB)
   - 下载地址：https://www.modelscope.cn/models/iic/SenseVoiceSmall-onnx-q...
   - FunASR的中文语音识别模型，支持多语言

4. **Kokoro-82M-v1.0-ONNX/** (~100MB)
   - 下载地址：https://github.com/remsky/Kokoro-FastAPI
   - 使用ONNX版本

5. **bge-small-zh-v1.5/** (~100MB)
   - 下载地址：https://huggingface.co/models
   - 搜索：bge-small-zh-v1.5-onnx

### 5. 运行程序

#### Web模式（推荐）

```bash
cd algorithm
python main.py --mode web
```

访问 http://localhost:8000

#### 命令行模式

```bash
cd algorithm
python main.py --mode cli
```

#### 演示模式

```bash
cd algorithm
python main.py --mode demo
```

#### 模拟模式（无模型文件）

```bash
cd algorithm
python main.py --mode web --use-mock
```

## API文档

启动Web服务器后，访问 http://localhost:8000/docs 查看完整API文档。

### 主要接口

#### 1. 聊天接口

```http
POST /api/chat
Content-Type: application/json

{
  "message": "今天天气怎么样？",
  "session_id": "default",
  "stream": false
}
```

#### 2. 健康记录

```http
POST /api/health/record
Content-Type: application/json

{
  "record_type": "blood_pressure",
  "value": "125/82",
  "unit": "mmHg",
  "notes": "早晨测量"
}
```

#### 3. 用药提醒

```http
POST /api/medication/add
Content-Type: application/json

{
  "medicine_name": "降压药",
  "dosage": "1片",
  "frequency": "每天2次",
  "time_slot": "早上8点,晚上8点"
}
```

#### 4. 紧急联系人

```http
POST /api/emergency/add
Content-Type: application/json

{
  "name": "张三",
  "phone": "13800138000",
  "relationship": "儿子"
}
```

## 配置说明

### 数据库配置

默认使用SQLite数据库，文件位于 `data/elderly_care.db`。

可以在代码中修改数据库路径：

```python
db = MemoryDatabase(db_path="your/custom/path.db")
```

### 模型配置

模型路径在各个模块中配置：

```python
# Qwen模型
brain = QwenBrain(model_path="models/qwen3-0.6b-q4_k_m.gguf")

# 跌倒检测
fall_detector = FallDetectionWorker(model_path="models/yolov8n-pose.onnx")

# 音频流水线
audio_pipeline = AudioPipeline(
    asr_model_path="models/sensevoice-small-onnx-quant/model_quant.onnx",
    tts_model_path="models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx"
)
```

## Docker部署

### 构建镜像

```bash
docker build -t elderly-care-agent .
```

### 运行容器

```bash
docker run -d \
  -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/models:/app/models \
  --name elderly-care \
  elderly-care-agent
```

## 开发指南

### 添加新工具

在 `tool_router.py` 中添加新的工具：

```python
def _handle_new_tool(self, text: str, match: re.Match) -> Dict:
    """处理新工具"""
    # 实现工具逻辑
    return {'response': '处理结果'}
```

然后在 `self.tools` 中注册：

```python
'new_tool': {
    'patterns': [r'匹配模式'],
    'handler': self._handle_new_tool
}
```

### 扩展健康记录类型

在 `memory_db.py` 中添加新的记录类型，并在 `brain.py` 中添加提取逻辑。

## 性能优化

### 模型量化

使用GGUF INT4量化可以大幅减少内存占用：

```bash
# 转换为GGUF格式
python convert.py qwen3-0.6b models/ --outtype q4_k_m
```

### 向量索引优化

调整Hnswlib参数以平衡性能和准确度：

```python
self.index.init_index(
    max_elements=10000,  # 最大元素数
    ef_construction=100,  # 构建时参数
    M=16                  # 连接数
)
```

## 常见问题

### 1. 模型文件不存在

使用 `--use-mock` 参数运行模拟模式：

```bash
python main.py --mode web --use-mock
```

### 2. 内存不足

- 使用INT4量化模型
- 减少上下文窗口大小
- 降低向量索引维度

### 3. 依赖安装失败

使用conda安装问题依赖：

```bash
conda install -c conda-forge llama-cpp-python hnswlib
```

## 测试

运行测试：

```bash
# 运行演示
python main.py --mode demo

# 单元测试（如果有）
pytest tests/
```

## 贡献

欢迎提交问题和改进建议！

## 许可证

MIT License

## 联系方式

- 项目地址：https://github.com/your-repo
- 问题反馈：https://github.com/your-repo/issues

---

**智护长伴 - 让AI服务于每个角落** 💕
