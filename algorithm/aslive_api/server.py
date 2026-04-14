"""
FastAPI服务器
实现Web API和SSE推流逻辑
"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
import json
import asyncio
import sys
import os
import base64
import io
from collections import deque
from pathlib import Path
import time
import uuid

from algorithm.agent import get_brain, get_tool_router, get_database
from algorithm.pipelines import get_fall_detector, get_audio_pipeline, create_mock_detector
from algorithm.tools import CompleteToolExecutor


# 创建FastAPI应用
app = FastAPI(
    title="智护长伴 - 端侧康养智能体",
    description="专为老年人设计的健康管理智能助手",
    version="1.0.0"
)

# 挂载静态文件目录
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


# 数据模型
class ChatRequest(BaseModel):
    """聊天请求模型"""
    message: str
    session_id: Optional[str] = "default"
    stream: bool = False


class ChatResponse(BaseModel):
    """聊天响应模型"""
    response: str
    tool_used: Optional[str] = None
    is_emergency: bool = False
    audio_url: Optional[str] = None


class HealthRecordRequest(BaseModel):
    """健康记录请求模型"""
    record_type: str
    value: str
    unit: str = ""
    notes: str = ""


class MedicationRequest(BaseModel):
    """用药提醒请求模型"""
    medicine_name: str
    dosage: str
    frequency: str
    time_slot: str = ""


class EmergencyContactRequest(BaseModel):
    """紧急联系人请求模型"""
    name: str
    phone: str
    relationship: str = ""


class AudioProcessRequest(BaseModel):
    """音频处理请求模型"""
    audio: str  # base64编码的音频数据
    session_id: Optional[str] = "default"


# 全局实例
brain = None
tool_router = None
db = None
fall_detector = None
audio_pipeline = None
tool_executor = CompleteToolExecutor()

_subscribers = set()
_event_buffer = deque(maxlen=200)
_event_seq = 0
_ui_queue = None
_ui_task = None

# 设备探测结果（启动时检测一次）
_device_status = {
    "camera": {"available": False, "detail": ""},
    "microphone": {"available": False, "detail": ""},
    "tts": {"available": False, "detail": ""},
    "asr": {"available": False, "detail": ""},
    "llm": {"available": False, "detail": ""},
}


def _probe_devices():
    """启动时探测硬件设备可用性"""
    import numpy as np
    from glob import glob

    _project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # ---- 摄像头 ----
    try:
        import cv2
        cap = cv2.VideoCapture(0)
        if cap.isOpened():
            ret, _ = cap.read()
            cap.release()
            _device_status["camera"] = {"available": ret, "detail": "可用" if ret else "无法读取画面"}
        else:
            _device_status["camera"] = {"available": False, "detail": "未检测到摄像头"}
    except Exception as e:
        _device_status["camera"] = {"available": False, "detail": str(e)[:60]}

    # ---- 麦克风 ----
    try:
        import sounddevice as sd
        info = sd.query_devices(kind="input")
        if info and info.get("max_input_channels", 0) > 0:
            _device_status["microphone"] = {"available": True, "detail": info.get("name", "可用")}
        else:
            _device_status["microphone"] = {"available": False, "detail": "无输入设备"}
    except Exception as e:
        _device_status["microphone"] = {"available": False, "detail": str(e)[:60]}

    # ---- TTS (Kokoro) ----
    tts_hits = glob(os.path.join(_project_root, "models", "*kokoro*", "**", "*.onnx"), recursive=True)
    _device_status["tts"] = {"available": bool(tts_hits), "detail": "Kokoro TTS 可用" if tts_hits else "模型文件缺失"}

    # ---- ASR (SenseVoice) ----
    asr_hits = glob(os.path.join(_project_root, "models", "*sensevoice*", "**", "*.onnx"), recursive=True)
    asr_ok = bool(asr_hits)
    _device_status["asr"] = {"available": asr_ok, "detail": "SenseVoice 可用" if asr_ok else "模型文件缺失"}

    # ---- LLM (Qwen) ----
    qwen_hits = glob(os.path.join(_project_root, "models", "*qwen*.gguf"))
    _device_status["llm"] = {"available": bool(qwen_hits), "detail": "Qwen 可用" if qwen_hits else "模型文件缺失"}

    print("[设备探测] " + " | ".join(f"{k}={'OK' if v['available'] else 'MISS'}" for k, v in _device_status.items()))


def set_ui_queue(ui_queue):
    global _ui_queue
    _ui_queue = ui_queue


async def broadcast_event(payload: Dict[str, Any]):
    global _event_seq
    _event_seq += 1
    event = {"id": _event_seq, "payload": payload}
    _event_buffer.append(event)
    dead = []
    for q in list(_subscribers):
        try:
            q.put_nowait(event)
        except Exception:
            dead.append(q)
    for q in dead:
        try:
            _subscribers.discard(q)
        except Exception:
            pass


async def _consume_ui_queue():
    while True:
        try:
            if _ui_queue is None:
                await asyncio.sleep(0.2)
                continue
            payload = await asyncio.to_thread(_ui_queue.get)
            # 验证 payload 可 JSON 序列化
            json.dumps(payload, ensure_ascii=False)
            await broadcast_event(payload)
        except Exception as e:
            print(f"[UI Queue Consumer] Error: {e}")
            await asyncio.sleep(0.1)


def _tts_dir() -> Path:
    p = Path(static_dir) / "generated_audio"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _sapi_tts_to_file(text: str) -> str | None:
    try:
        import pyttsx3
    except Exception:
        return None

    try:
        out_name = f"{int(time.time())}_{uuid.uuid4().hex}.wav"
        out_path = _tts_dir() / out_name
        engine = pyttsx3.init()
        engine.setProperty("rate", 170)
        engine.save_to_file(text, str(out_path))
        engine.runAndWait()
        return f"/static/generated_audio/{out_name}"
    except Exception:
        return None


async def synthesize_audio_url(text: str) -> str | None:
    if not text:
        return None
    return await asyncio.to_thread(_sapi_tts_to_file, text)


def initialize_services(use_mock: bool = False):
    """初始化所有服务"""
    global brain, tool_router, db, fall_detector, audio_pipeline

    try:
        # 初始化数据库
        db = get_database()
        print("[OK] 数据库初始化成功")

        # 初始化大脑
        brain = get_brain()
        print("[OK] 大脑初始化成功")

        # 初始化工具路由器
        tool_router = get_tool_router()
        print("[OK] 工具路由器初始化成功")

        # 初始化跌倒检测器
        if use_mock:
            fall_detector = create_mock_detector()
            print("[OK] 模拟跌倒检测器初始化成功")
        else:
            fall_detector = get_fall_detector()
            print("[OK] 跌倒检测器初始化成功")

        # 初始化音频流水线
        audio_pipeline = get_audio_pipeline(use_mock=use_mock)
        print("[OK] 音频流水线初始化成功")

        return True

    except Exception as e:
        print(f"[ERROR] 服务初始化失败: {e}")
        return False


# API路由

@app.get("/")
async def root():
    """根路径，返回首页"""
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        with open(index_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        return HTMLResponse(content=html_content)
    else:
        return {
            "message": "智护长伴 - 端侧康养智能体",
            "version": "1.0.0",
            "status": "running"
        }


@app.get("/favicon.ico")
async def favicon():
    icon_path = os.path.join(static_dir, "favicon.svg")
    if os.path.exists(icon_path):
        return FileResponse(icon_path)
    raise HTTPException(status_code=404, detail="favicon not found")


@app.on_event("startup")
async def _startup():
    global _ui_task
    if _ui_task is None:
        _ui_task = asyncio.create_task(_consume_ui_queue())


@app.get("/events/stream")
@app.get("/api/events/stream")
async def events_stream():
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)

    async def gen():
        try:
            while True:
                event = await q.get()
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            _subscribers.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/events/poll")
@app.get("/api/events/poll")
async def events_poll(since: int = 0):
    events = [e for e in list(_event_buffer) if e["id"] > since]
    return {"events": events, "latest": _event_seq}


@app.post("/api/chat")
async def chat(request: ChatRequest) -> ChatResponse:
    """
    处理聊天请求

    Args:
        request: 聊天请求

    Returns:
        聊天响应
    """
    try:
        # 保存用户消息到数据库
        db.add_conversation(
            role='user',
            content=request.message,
            session_id=request.session_id
        )

        # 首先检查是否需要工具调用
        tool_result = tool_router.route(request.message)

        if tool_result:
            # 工具被调用
            response_text = tool_result['response']
            tool_used = tool_result.get('tool', 'unknown')
            is_emergency = tool_used == 'emergency'
        else:
            # 使用大脑生成回复
            response_text = brain.chat(
                user_input=request.message,
                session_id=request.session_id,
                stream=False
            )
            tool_used = None
            is_emergency = False

        # 保存助手回复到数据库
        db.add_conversation(
            role='assistant',
            content=response_text,
            session_id=request.session_id
        )

        audio_url = await synthesize_audio_url(response_text)

        if tool_used:
            await broadcast_event({'type': 'tool_executed', 'data': {'tool': tool_used, 'args': tool_result.get('args') if tool_result else {}}})
        await broadcast_event({'type': 'conversation', 'data': {'user_input': request.message, 'response': response_text, 'tool_used': tool_used, 'audio_url': audio_url}})

        return ChatResponse(
            response=response_text,
            tool_used=tool_used,
            is_emergency=is_emergency,
            audio_url=audio_url
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class SmartHomeControlRequest(BaseModel):
    device: str
    location: Optional[str] = None
    action: str
    temperature: Optional[int] = None
    mode: Optional[str] = None


@app.post("/api/smart-home/control")
async def smart_home_control(request: SmartHomeControlRequest):
    device_map = {
        "light": "turn_on_light",
        "ac": "adjust_ac",
        "curtain": "open_curtain",
        "tv": "control_tv",
        "music": "play_music",
    }
    tool_name = device_map.get(request.device)
    if not tool_name or tool_name not in tool_executor.tools:
        raise HTTPException(status_code=400, detail="unsupported device")

    args: Dict[str, Any] = {}
    if request.location:
        args["location"] = request.location
    if request.action:
        args["action"] = request.action
    if request.temperature is not None:
        args["temperature"] = request.temperature
    if request.mode:
        args["mode"] = request.mode

    response_text = tool_executor.tools[tool_name].execute(args)
    await broadcast_event({"type": "tool_executed", "data": {"tool": tool_name, "args": args}})
    await broadcast_event({"type": "conversation", "data": {"user_input": f"{request.action}{request.location or ''}{request.device}", "response": response_text, "tool_used": tool_name}})
    return {"success": True, "response": response_text}


@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    """
    处理流式聊天请求（SSE）

    Args:
        request: 聊天请求

    Returns:
        流式响应
    """
    async def generate():
        try:
            # 保存用户消息
            db.add_conversation(
                role='user',
                content=request.message,
                session_id=request.session_id
            )

            # 检查工具调用
            tool_result = tool_router.route(request.message)

            if tool_result:
                # 工具调用直接返回
                response_text = tool_result['response']
                yield f"data: {json.dumps({'content': response_text, 'done': True})}\n\n"
            else:
                # 流式生成回复
                full_response = ""
                for chunk in brain.chat(
                    user_input=request.message,
                    session_id=request.session_id,
                    stream=True
                ):
                    full_response += chunk
                    yield f"data: {json.dumps({'content': chunk, 'done': False})}\n\n"

                # 发送结束信号
                yield f"data: {json.dumps({'content': '', 'done': True})}\n\n"

                # 保存完整回复
                db.add_conversation(
                    role='assistant',
                    content=full_response,
                    session_id=request.session_id
                )

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e), 'done': True})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/api/health")
async def health_check():
    """健康检查接口"""
    return {
        "status": "healthy",
        "services": {
            "brain": brain is not None,
            "tool_router": tool_router is not None,
            "database": db is not None,
            "fall_detector": fall_detector is not None,
            "audio_pipeline": audio_pipeline is not None
        }
    }


@app.get("/api/devices/status")
async def devices_status():
    """返回启动时探测的设备可用性状态"""
    return {"devices": _device_status}


@app.get("/api/conversations/{session_id}")
async def get_conversations(session_id: str, limit: int = 10):
    """获取对话历史"""
    try:
        conversations = db.get_recent_conversations(session_id, limit)
        return {"conversations": conversations}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/health/record")
async def add_health_record(request: HealthRecordRequest):
    """添加健康记录"""
    try:
        record_id = db.add_health_record(
            record_type=request.record_type,
            value=request.value,
            unit=request.unit,
            notes=request.notes
        )
        return {"record_id": record_id, "message": "健康记录添加成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health/records")
async def get_health_records(record_type: str = "", limit: int = 10):
    """获取健康记录"""
    try:
        records = db.get_recent_health_records(record_type, limit)
        return {"records": records}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/medication/add")
async def add_medication(request: MedicationRequest):
    """添加用药提醒"""
    try:
        med_id = db.add_medication_reminder(
            medicine_name=request.medicine_name,
            dosage=request.dosage,
            frequency=request.frequency,
            time_slot=request.time_slot
        )
        return {"medication_id": med_id, "message": "用药提醒添加成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/medication/list")
async def list_medications():
    """获取用药提醒列表"""
    try:
        medications = db.get_active_medications()
        return {"medications": medications}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/emergency/add")
async def add_emergency_contact(request: EmergencyContactRequest):
    """添加紧急联系人"""
    try:
        contact_id = db.add_emergency_contact(
            name=request.name,
            phone=request.phone,
            relationship=request.relationship
        )
        return {"contact_id": contact_id, "message": "紧急联系人添加成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/emergency/list")
async def list_emergency_contacts():
    """获取紧急联系人列表"""
    try:
        contacts = db.get_emergency_contacts()
        return {"contacts": contacts}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/emergency/contacts")
async def list_emergency_contacts_alias():
    return await list_emergency_contacts()


@app.get("/api/fall/status")
async def fall_detection_status():
    """获取跌倒检测状态"""
    try:
        if fall_detector:
            is_fall = fall_detector.is_fall_detected()
            return {
                "fall_detected": is_fall,
                "detector_active": True
            }
        else:
            return {
                "fall_detected": False,
                "detector_active": False
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/audio/process")
async def process_audio(request: AudioProcessRequest):
    """
    处理音频输入：ASR → LLM → TTS

    Args:
        request: 包含base64编码音频的请求

    Returns:
        识别文本、AI回复和TTS音频
    """
    try:
        # 解码base64音频
        audio_bytes = base64.b64decode(request.audio)

        # ASR: 语音转文字
        if audio_pipeline:
            # 处理音频数据：将bytes转换为numpy数组
            import numpy as np
            import wave

            try:
                # 尝试将音频字节转换为WAV格式
                audio_buffer = io.BytesIO(audio_bytes)

                # 尝试读取为WAV文件
                try:
                    with wave.open(audio_buffer, 'rb') as wav_file:
                        sample_rate = wav_file.getframerate()
                        frames = wav_file.readframes(wav_file.getnframes())
                        audio_data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

                        # 转录音频
                        result = audio_pipeline.transcribe(audio_data, sample_rate)
                        print(f"[DEBUG] ASR Result: {result}")
                        text = result.get('text', '')
                        print(f"[DEBUG] Extracted text: '{text}'")

                except Exception as wav_error:
                    # 如果不是WAV格式，尝试使用原始字节
                    print(f"WAV解析失败，尝试原始音频: {wav_error}")
                    audio_data = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                    result = audio_pipeline.transcribe(audio_data, 16000)
                    text = result.get('text', '')

            except Exception as asr_error:
                print(f"ASR处理失败: {asr_error}")
                import traceback
                traceback.print_exc()
                text = ""
        else:
            text = "(音频管道未初始化)"

        if not text or text.strip() == "":
            return {
                "text": None,
                "response": "抱歉，我没有听清您说的话。请再说一次。",
                "audio": None
            }

        # 保存用户消息
        db.add_conversation(
            role='user',
            content=text,
            session_id=request.session_id
        )

        # 检查是否需要工具调用
        tool_result = tool_router.route(text)

        if tool_result:
            # 工具被调用
            response_text = tool_result['response']
            tool_used = tool_result.get('tool', 'unknown')
            is_emergency = tool_used == 'emergency'
        else:
            # LLM生成回复
            response_text = brain.chat(
                user_input=text,
                session_id=request.session_id,
                stream=False
            )
            tool_used = None
            is_emergency = False

        # 保存助手回复
        db.add_conversation(
            role='assistant',
            content=response_text,
            session_id=request.session_id
        )

        audio_url = await synthesize_audio_url(response_text)

        if tool_used:
            await broadcast_event({'type': 'tool_executed', 'data': {'tool': tool_used, 'args': tool_result.get('args') if tool_result else {}}})
        await broadcast_event({'type': 'conversation', 'data': {'user_input': text, 'response': response_text, 'tool_used': tool_used, 'audio_url': audio_url}})

        tts_base64 = None

        return {
            "text": text,
            "response": response_text,
            "audio": tts_base64,
            "audio_url": audio_url,
            "is_emergency": is_emergency
        }

    except Exception as e:
        print(f"音频处理错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/emergency/trigger")
async def trigger_emergency():
    """
    触发紧急求助

    Returns:
        紧急联系人和TTS音频
    """
    try:
        # 获取紧急联系人
        contacts = db.get_emergency_contacts()

        # 生成紧急消息
        if contacts:
            contact_list = "\n".join([
                f"{c.get('name', '联系人')} ({c.get('relationship', '')}): {c.get('phone', '')}"
                for c in contacts
            ])
            response_text = f"正在为您联系紧急联系人：\n{contact_list}\n\n请不要慌张，帮助即将到来。"
        else:
            response_text = "紧急求助已触发！请直接拨打120急救电话。"

        tts_base64 = None

        return {
            "message": "紧急求助已触发",
            "contacts": contacts,
            "audio": tts_base64
        }

    except Exception as e:
        print(f"紧急求助错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# 启动事件
@app.on_event("startup")
async def startup_event():
    """应用启动时的初始化"""
    print("=" * 50)
    print("智护长伴 - 端侧康养智能体")
    print("=" * 50)

    # 探测硬件设备
    _probe_devices()

    # 如果 main.py 没有预先初始化服务，这里作为兜底
    if brain is None:
        print("[启动] main.py 未初始化服务，使用兜底初始化")
        success = initialize_services(use_mock=True)
    else:
        print("[启动] 服务已由 main.py 初始化")
        success = True

    if success:
        print("=" * 50)
        print("所有服务初始化完成！")
        print("服务器已启动，访问 http://localhost:8000")
        print("=" * 50)
    else:
        print("=" * 50)
        print("服务初始化失败，请检查配置")
        print("=" * 50)


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭时的清理"""
    print("正在关闭服务...")
    if db:
        db.close()
    print("服务已关闭")


# 主函数
def main():
    """主函数，用于开发测试"""
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )


if __name__ == "__main__":
    main()
