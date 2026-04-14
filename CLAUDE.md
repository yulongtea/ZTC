# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

"智护长伴" (Elderly Care Assistant) is an edge-side AI healthcare companion designed for resource-constrained devices (<6 TOPS, 4GB RAM). It provides health management, medication reminders, emergency assistance, fall detection, and smart home control for elderly users through voice and web interfaces.

**Architecture Version**: v2.0 - Event-Driven Architecture (EDA)

**Key Design Principles**:
- **Mock Mode Support**: `--use-mock` flag allows most functionality without actual model files
- **Event-Driven**: Based on Event Bus for complete decoupling
- **Three-Tier Routing**: Critical emergencies → Care reminders → Natural conversation
- **Elderly-Friendly Design**: Large fonts, high contrast, simple operations
- **Privacy-First**: All data processed locally, no cloud APIs

## Running the Application

```bash
# Web mode (recommended) with mock models
cd algorithm
python main.py --mode web --use-mock

# Web mode with real models (requires downloaded models)
python main.py --mode web

# CLI interactive mode
python main.py --mode cli --use-mock

# Demo mode (runs predefined scenarios)
python main.py --mode demo --use-mock
```

**Web interface**: http://localhost:8000
**API docs**: http://localhost:8000/docs

## Entry Point Requirements (Competition)

According to competition rules, the main entry must be:
- **File name**: `algorithm/main.py`
- **Function name**: `run()`
- The `run()` function accepts `mode` and `use_mock` parameters

**Do NOT rename or move** `algorithm/main.py` or change the `run()` function signature.

## Architecture (v2.0 Event-Driven)

### Event Bus Core (algorithm/core/)

- **event_bus.py** (`EventBus`): Multiprocessing.Queue-based event bus with priority queuing
- **event_packet.py** (`EventPacket`): Standardized event packet format (video_event, speech_text)
- **base_pipeline.py** (`EventProducer`, `EventConsumer`): Base classes for pipeline components

### Event Producers (algorithm/producers/)

- **video_pipeline.py** (`VideoPipeline`): Visual perception pipeline
  - 10 FPS frame extraction
  - YOLOv8 pose detection
  - Action analysis (fall/sitting/drinking)
  - Sends video_event packets

- **audio_pipeline.py** (`AudioPipeline`): Voice interaction pipeline
  - Microphone listening
  - VAD (Voice Activity Detection)
  - SenseVoice ASR
  - Sends speech_text packets

### Event Consumers (algorithm/consumers/)

- **agent_pipeline.py** (`AgentPipeline`): Main control center with **Three-Tier Routing**
  - **Route 0 (Critical)**: Fall detection → RuleEngine → Bypass LLM, direct alarm
  - **Route 1 (Care)**: Sitting/drinking → ContextBuilder → Qwen generates care message
  - **Route 2 (Conversation)**: Speech input → RAG retrieval → ContextBuilder → Qwen → ToolExecutor

### Agent Core (algorithm/agent/)

- **brain.py** (`QwenBrain`): LLM-based dialogue engine using llama-cpp-python with GGUF-quantized Qwen models
- **context_builder.py** (`ContextBuilder`): Dynamic context injection system
  - Integrates visual perception info
  - Integrates RAG retrieval results
  - Assembles rich-text prompts
- **tool_router.py** (`ToolRouter`): Legacy regex-based tool router (preserved for compatibility)
- **memory_db.py** (`MemoryDatabase`): SQLite database + optional Hnswlib vector index

### Tool System (algorithm/tools/)

- **base.py** (`Tool`): Abstract base class for all tools
- **executor.py** (`ToolExecutor`): Parses `<tool:xxx, args:{...}>` tags and executes tools
- **health_tools.py**: Health data recording and query tools
- **reminder_tools.py**: Medication reminder tools
- **hardware_tools.py**: Smart home control tools (lights, AC, curtains, TV, music) - **Frontend display only**

### Prompt Configuration (algorithm/prompts/)

- **system_prompt.yaml**: Externalized prompt configuration
  - System prompt
  - Available tools
  - Few-shot examples
  - Edit without code changes

### API Layer (algorithm/aslive_api/)

- **server.py**: FastAPI server with SSE (Server-Sent Events) streaming
  - `/api/events/stream`: Real-time event streaming
  - `/api/chat`: Chat endpoint
  - `/api/health/*`: Health data management
  - `/api/smart-home/control`: Smart home control (frontend display)

### Frontend (algorithm/aslive_api/static/)

- **index.html**: Elderly-friendly web interface
  - Real-time event monitoring
  - Voice interaction
  - Smart home control
  - Health data display
  - Emergency assistance
- **styles.css**: Elderly-friendly styles (large fonts, high contrast)
- **app.js**: Application logic with SSE connection

### Data Flow (v2.0)

```
┌─────────────────────────────────────────────────────────────┐
│                    Event Bus (Queue)                        │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Priority Queue: [high_priority] -> [normal_priority]  │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
         ▲                                    ▼
         │                                    │
    ┌────┴─────┐                      ┌──────┴────────┐
    │ Producer │                      │   Consumer    │
    │          │                      │                │
    │[Video]   │                      │  [Agent       │
    │[Audio]   │                      │   Pipeline]   │
    └──────────┘                      │                │
                                      │  三级路由:     │
                                      │  0. 生死线     │
                                      │  1. 行为关怀   │
                                      │  2. 自然对话   │
                                      └───────┬────────┘
                                              │
         ┌────────────────────────────────────┼───────────────────┐
         │                                    │                   │
         ▼                                    ▼                   ▼
  ┌─────────────┐                   ┌──────────────┐    ┌─────────────┐
  │ RuleEngine  │                   │ QwenBrain    │    │ ToolExecutor│
  │ (高危短路)  │                   │ + Context    │    │ (工具执行)  │
  └─────────────┘                   │  Builder     │    └─────────────┘
                                    └──────────────┘
```

## Model Files (models/)

Required models (all optional - project works in mock mode without them):

| Model | Purpose | Format | Source |
|-------|---------|--------|--------|
| `qwen3-0.6b-q4_k_m.gguf` | LLM dialogue brain | GGUF INT4 | Hugging Face |
| `yolov8n-pose.onnx` | Fall detection | ONNX | Ultralytics |
| `sensevoice-small-onnx-quant/model_quant.onnx` | Speech recognition | ONNX | FunASR (ModelScope) |
| `Kokoro-82M-v1.0-ONNX/model_quantized.onnx` | Speech synthesis | ONNX | Kokoro-FastAPI |
| `bge-small-zh-v1.5/model_quantized.onnx` | Semantic search embeddings | ONNX | Hugging Face |

**Note**: ASR 统一采用 SenseVoice。

## Common Development Tasks

### Adding a New Tool

**v2.0 Method (Recommended)**:

1. Create a new file in `algorithm/tools/` (e.g., `my_tool.py`):

```python
from algorithm.tools import Tool

class MyCustomTool(Tool):
    @property
    def name(self) -> str:
        return "my_tool"

    @property
    def description(self) -> str:
        return "My custom tool description"

    def execute(self, args: dict) -> str:
        # Execute tool logic
        result = do_something(args)
        return f"Operation completed: {result}"

    def validate_args(self, args: dict) -> bool:
        # Validate arguments
        return 'param' in args
```

2. Register in `algorithm/tools/__init__.py`:

```python
from .my_tool import MyCustomTool

class CompleteToolExecutor(ToolExecutor):
    def _register_default_tools(self):
        # ... existing tools ...
        self.register_tool(MyCustomTool())
```

**Legacy Method** (still supported):

Add regex patterns in `algorithm/agent/tool_router.py`:

```python
'new_tool': {
    'patterns': [r'pattern1', r'pattern2'],
    'handler': self._handle_new_tool
}
```

### Modifying System Prompts

Edit `algorithm/prompts/system_prompt.yaml`:

```yaml
system_prompt: |
  【角色设定】
  你是"智护长伴"...
  # Modify the system prompt here

few_shot_examples: |
  【交互示例】
  # Add or modify few-shot examples here
```

Restart the system for changes to take effect.

### Creating Custom Pipelines

**Event Producer Example**:

```python
from algorithm.core import EventProducer, EventPacket

class MyProducer(EventProducer):
    def __init__(self, event_bus):
        super().__init__(event_bus, name="MyProducer")

    def initialize(self):
        # Initialize resources
        pass

    def process(self):
        # Processing logic
        data = self._get_data()

        # Send event
        event = EventPacket(
            type='my_event',
            priority='normal',
            data={'value': data}
        )
        self.send_event(event)

    def cleanup(self):
        # Cleanup resources
        pass
```

**Event Consumer Example**:

```python
from algorithm.core import EventConsumer

class MyConsumer(EventConsumer):
    def __init__(self, event_bus):
        super().__init__(event_bus, name="MyConsumer")

    def initialize(self):
        # Initialize resources
        pass

    def handle_event(self, event):
        if event.type == 'my_event':
            # Handle event
            value = event.data['value']
            print(f"Received event: {value}")

    def cleanup(self):
        # Cleanup resources
        pass
```

### Testing Without Models

Use `--use-mock` flag. Mock implementations:
- `QwenBrain._mock_response()`: Keyword-based responses
- `MockVideoPipeline`: Simulates video events
- `MockAudioPipeline`: Simulates speech events
- `MockFallDetector`: Simulates fall state

### Smart Home Control (Frontend Display Only)

**Note**: All smart home controls are displayed on the frontend only. No actual hardware control is performed.

**Voice Control Example**:
- User says: "帮我打开客厅的灯"
- LLM generates: `<tool:turn_on_light, args:{"location":"客厅"}>`
- ToolExecutor parses and executes
- Frontend receives event and updates button state to "开"

**Manual Control Example**:
- User clicks "客厅灯" button
- Frontend toggles state
- Shows feedback: "已帮您打开客厅的灯"
- Sends event to backend (for logging)

## Dependencies Installation

```bash
# Standard pip install
pip install -r requirements.txt

# If compilation fails, use conda for problematic packages
conda install -c conda-forge llama-cpp-python hnswlib

# Docker build
docker build -t elderly-care-agent .
```

**Environment**: `ZTC_py_base` (conda environment)

## Important Constraints

- **Chinese language focus**: System prompts and responses use simplified Chinese, addressing users as "爷爷/奶奶" (Grandpa/Grandma)
- **Low resource target**: Designed for 4GB RAM, CPU-only edge devices (<6 TOPS)
- **Privacy-first**: All data processed locally, no cloud APIs
- **Competition compliance**: Must maintain `algorithm/main.py` with `run()` function as entry point
- **Elderly-friendly design**: Large fonts (18-42px), high contrast, simple operations
- **Event-driven architecture**: All modules communicate through Event Bus
- **Mock mode supported**: Development and testing possible without model files

## File Locations Reference

### Core Modules
- Event Bus: `algorithm/core/event_bus.py`
- Event Packets: `algorithm/core/event_packet.py`
- Pipeline Base: `algorithm/core/base_pipeline.py`

### Producers & Consumers
- Video Pipeline: `algorithm/producers/video_pipeline.py`
- Audio Pipeline: `algorithm/producers/audio_pipeline.py`
- Agent Pipeline: `algorithm/consumers/agent_pipeline.py`

### Agent & Tools
- Qwen Brain: `algorithm/agent/brain.py`
- Context Builder: `algorithm/agent/context_builder.py`
- Tool Router: `algorithm/agent/tool_router.py`
- Memory DB: `algorithm/agent/memory_db.py`
- Tool Base: `algorithm/tools/base.py`
- Tool Executor: `algorithm/tools/executor.py`
- Health Tools: `algorithm/tools/health_tools.py`
- Hardware Tools: `algorithm/tools/hardware_tools.py`

### Configuration
- System Prompt: `algorithm/prompts/system_prompt.yaml`

### API & Frontend
- FastAPI Server: `algorithm/aslive_api/server.py`
- Frontend HTML: `algorithm/aslive_api/static/index.html`
- Frontend CSS: `algorithm/aslive_api/static/styles.css`
- Frontend JS: `algorithm/aslive_api/static/app.js`

### Entry Point
- Main Entry: `algorithm/main.py` (⚠️ DO NOT MODIFY)

### Data & Models
- Database: `data/elderly_care.db` (auto-created)
- Vector Index: `data/index.bin` (auto-created if Hnswlib available)
- Models Directory: `models/`

### Documentation
- Quick Start: `docs/QUICK_START.md`
- Architecture Guide: `docs/EVENT_ARCHITECTURE_GUIDE.md`
- Refactoring Summary: `docs/REFACTORING_SUMMARY.md`
- Design Document: `docs/plans/2025-04-13-refactoring-design.md`

## Architecture Benefits

### v2.0 Improvements

1. **Complete Decoupling**: Modules communicate through Event Bus only
2. **Three-Tier Routing**: Critical > Care > Conversation priority handling
3. **Externalized Prompts**: YAML configuration, no code changes needed
4. **Plugin Tools**: Easy to add new tools by extending Tool base class
5. **Elderly-Friendly UI**: Large fonts, high contrast, simple operations
6. **Smart Home Integration**: Frontend display for hardware control
7. **Real-time Events**: SSE streaming for live updates

### Migration from v1.0

The v1.0 components are preserved for backward compatibility:
- `algorithm/pipelines/video_worker.py` (original video worker)
- `algorithm/pipelines/audio_worker.py` (original audio worker)
- `algorithm/agent/tool_router.py` (original tool router)

New development should use the v2.0 event-driven architecture.

## Debugging & Monitoring

### Enable Verbose Logging

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Monitor Event Bus

```python
from algorithm.core import EventBus

event_bus = EventBus()
print(f"Queue sizes: {event_bus.size()}")
print(f"Is empty: {event_bus.is_empty()}")
```

### Frontend Event Monitoring

Open browser console to see SSE events in real-time.

## Performance Optimization Tips

1. **Use Mock Mode for Development**: `--use-mock` flag
2. **Adjust Frame Rate**: Lower Video Pipeline FPS to reduce CPU usage
3. **Limit Queue Sizes**: Prevent memory overflow
4. **GPU Acceleration**: Enable if available for Qwen and YOLO

## Common Issues & Solutions

### Issue: Event Bus not receiving events
**Solution**: Check if producer/consumer processes are running properly

### Issue: Tool calls not working
**Solution**: Verify tool is registered in CompleteToolExecutor

### Issue: Prompt changes not taking effect
**Solution**: Restart the system after editing system_prompt.yaml

### Issue: Frontend not updating
**Solution**: Check SSE connection in browser console

## Additional Resources

- **Project README**: [README.md](../README.md)
- **Quick Start Guide**: [docs/QUICK_START.md](QUICK_START.md)
- **Architecture Guide**: [docs/EVENT_ARCHITECTURE_GUIDE.md](EVENT_ARCHITECTURE_GUIDE.md)
- **Refactoring Report**: [docs/REFACTORING_SUMMARY.md](REFACTORING_SUMMARY.md)
- **Final Report**: [docs/FINAL_REPORT.md](FINAL_REPORT.md)

## Version History

- **v2.0** (2025-04-13): Event-Driven Architecture refactoring
  - Event Bus implementation
  - Three-tier routing mechanism
  - Plugin-based tool system
  - Externalized prompt configuration
  - Elderly-friendly frontend redesign
  - Smart home control integration

- **v1.0**: Original architecture
  - Multi-process pipelines
  - Regex-based tool routing
  - Hard-coded prompts
