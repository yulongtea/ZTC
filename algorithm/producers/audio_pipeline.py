"""
Audio Pipeline - 语音交互流水线
继承EventProducer，监听麦克风、VAD切段、ASR转写、发送语音事件
"""
import time
import queue
import numpy as np
from pathlib import Path
import sys

# 添加项目路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from algorithm.core.base_pipeline import EventProducer
from algorithm.core.event_packet import EventPacket, create_speech_event


class AudioPipeline(EventProducer):
    """
    语音交互流水线

    功能：
    1. 监听麦克风
    2. VAD（语音活动检测）切段
    3. SenseVoice ASR转写
    4. 发送speech_text事件到Event Bus
    """

    def __init__(self, event_bus, use_mock: bool = False):
        """
        初始化Audio Pipeline

        Args:
            event_bus: 事件总线
            use_mock: 是否使用模拟模式（不真实监听麦克风）
        """
        super().__init__(event_bus, name="AudioPipeline")
        self.use_mock = use_mock

        self.asr_worker = None

        # VAD参数
        self.sample_rate = 16000
        self.block_size = 1024
        self.energy_threshold = 0.01
        self.silence_threshold = 0.6
        self.min_speech_duration = 0.8

        self._audio_q = None
        self._stream = None
        self._in_speech = False
        self._speech_chunks = []
        self._silence_samples = 0

    def _init_audio_pipeline(self):
        """初始化音频流水线"""
        if self.use_mock:
            print(f"[{self.name}] Using mock audio pipeline")
            return

        try:
            from algorithm.pipelines.audio_worker import AudioPipeline as AsrWorker
            self.asr_worker = AsrWorker()
            print(f"[{self.name}] ASR worker initialized")
        except Exception as e:
            print(f"[{self.name}] Warning: Could not init audio pipeline: {e}")
            print(f"[{self.name}] Falling back to mock mode")
            self.use_mock = True

    def initialize(self):
        """初始化资源"""
        if self.use_mock:
            print(f"[{self.name}] Mock audio pipeline initialized")
        else:
            self._init_audio_pipeline()
            try:
                import sounddevice as sd
                self._audio_q = queue.Queue(maxsize=200)

                def callback(indata, frames, time_info, status):
                    if status:
                        return
                    try:
                        self._audio_q.put_nowait(indata.copy())
                    except queue.Full:
                        pass

                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="float32",
                    blocksize=self.block_size,
                    callback=callback,
                )
                self._stream.start()
                print(f"[{self.name}] Microphone stream started (sr={self.sample_rate})")
            except Exception as e:
                print(f"[{self.name}] Microphone init failed: {e}")
                self.use_mock = True

    def process(self):
        """处理逻辑（循环调用）"""
        if self.use_mock:
            # 模拟模式：不真实监听
            time.sleep(1)
            return

        if self._audio_q is None:
            time.sleep(0.1)
            return

        try:
            chunk = self._audio_q.get(timeout=0.2)
            audio = chunk.reshape(-1)
            rms = float((audio ** 2).mean() ** 0.5)

            if rms >= self.energy_threshold:
                if not self._in_speech:
                    self._in_speech = True
                    self._speech_chunks = []
                    self._silence_samples = 0
                self._speech_chunks.append(chunk)
                self._silence_samples = 0
                return

            if not self._in_speech:
                return

            self._speech_chunks.append(chunk)
            self._silence_samples += len(audio)

            silence_sec = self._silence_samples / float(self.sample_rate)
            speech_samples = sum(c.size for c in self._speech_chunks)
            speech_sec = speech_samples / float(self.sample_rate)

            if silence_sec < self.silence_threshold:
                return

            self._in_speech = False
            self._silence_samples = 0

            if speech_sec < self.min_speech_duration:
                self._speech_chunks = []
                return

            segment = np.concatenate(self._speech_chunks, axis=0).reshape(-1).astype(np.float32)
            self._speech_chunks = []

            text = self._transcribe(segment)
            if text:
                event = create_speech_event(text=text, is_final=True)
                self.send_event(event)
                print(f"[{self.name}] 🎤 Transcribed: {text}")

        except Exception as e:
            if isinstance(e, queue.Empty):
                return
            print(f"[{self.name}] Error in process: {e}")

    def _transcribe(self, audio_segment) -> str:
        """
        语音转写

        Args:
            audio_segment: 音频片段

        Returns:
            转写文本
        """
        if self.asr_worker is None:
            return ""

        try:
            res = self.asr_worker.transcribe(audio_segment, sample_rate=self.sample_rate)
            if isinstance(res, dict):
                return (res.get("text") or "").strip()
            if isinstance(res, str):
                return res.strip()
        except Exception as e:
            print(f"[{self.name}] ASR error: {e}")

        return ""

    def transcribe_text(self, text: str):
        """
        外部调用：直接发送文本（模拟语音输入）

        Args:
            text: 文本内容
        """
        event = create_speech_event(text=text, is_final=True)
        self.send_event(event)
        print(f"[{self.name}] 🎤 External input: {text}")

    def cleanup(self):
        """清理资源"""
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
        print(f"[{self.name}] Resources cleaned up")


# 模拟Audio Pipeline（用于没有麦克风的情况）
class MockAudioPipeline(EventProducer):
    """
    模拟Audio Pipeline

    用于测试和演示，不需要真实的麦克风
    """

    def __init__(self, event_bus):
        super().__init__(event_bus, name="MockAudioPipeline")

    def initialize(self):
        """初始化"""
        print(f"[{self.name}] Mock audio pipeline initialized")

    def process(self):
        """模拟处理"""
        time.sleep(1)  # 不自动发送事件

    def simulate_speech(self, text: str):
        """
        模拟语音输入（外部调用）

        Args:
            text: 模拟的语音转写文本
        """
        event = create_speech_event(text=text, is_final=True)
        self.send_event(event)
        print(f"[{self.name}] 🎤 Simulated speech: {text}")

    def cleanup(self):
        """清理"""
        print(f"[{self.name}] Mock audio pipeline cleaned up")
