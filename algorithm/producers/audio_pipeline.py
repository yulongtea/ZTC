"""
Audio Pipeline - 语音交互流水线
继承EventProducer，监听麦克风、WebRTC VAD切段、ASR转写、发送语音事件

v2.3 重构：
1. 仅使用 WebRTC VAD
2. 异步 ASR 转写 - 避免阻塞麦克风监听
3. 去重机制 - 避免同一段语音被重复识别
4. AEC 回声消除 - TTS 播放期间丢弃麦克风帧，防止自拾取
"""
import time
import queue
import multiprocessing
import numpy as np
from pathlib import Path
import sys
import concurrent.futures
import hashlib
from typing import Optional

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
    2. WebRTC VAD（语音活动检测）切段
    3. SenseVoice ASR转写
    4. 发送speech_text事件到Event Bus
    """

    def __init__(self, event_bus, use_mock: bool = False):
        super().__init__(event_bus, name="AudioPipeline")
        self.use_mock = use_mock

        self.asr_worker = None

        # 音频参数
        self.sample_rate = 16000
        # WebRTC VAD 只接受 10/20/30ms 帧
        # 30ms @ 16kHz = 480 samples
        self._vad_frame_size = 480

        # VAD 参数
        self._vad = None
        self._vad_aggressiveness = 3  # 0-3, 3 = 最积极过滤噪音

        # 语音检测参数
        self.silence_threshold = 0.6    # 静音多少秒后认为说完
        self.min_speech_duration = 0.8  # 最短语音时长
        self.max_speech_duration = 30.0 # 最长语音时长

        # 状态
        self._audio_q = None
        self._stream = None
        self._in_speech = False
        self._speech_chunks = []
        self._silence_frames = 0
        self._speech_frames = 0

        # 异步 ASR 线程池
        self._executor = None

        # 去重：记录最近发送过的文本 hash
        self._recent_hashes = []
        self._max_recent_hashes = 20

        # AEC 回声消除：TTS 播放期间静默麦克风
        self._tts_playing = multiprocessing.Event()

    def _init_audio_pipeline(self):
        """初始化音频流水线"""
        if self.use_mock:
            print(f"[{self.name}] Using mock audio pipeline")
            return

        # 强制要求 webrtcvad
        try:
            import webrtcvad
            self._vad = webrtcvad.Vad(self._vad_aggressiveness)
            print(f"[{self.name}] WebRTC VAD initialized (aggressiveness={self._vad_aggressiveness})")
        except ImportError:
            print(f"[{self.name}] FATAL: webrtcvad not installed! Run: pip install webrtcvad")
            raise RuntimeError("webrtcvad is required. Install with: pip install webrtcvad")

        # 初始化 ASR Worker
        try:
            from algorithm.pipelines.audio_worker import AudioPipeline as AsrWorker
            self.asr_worker = AsrWorker()
            print(f"[{self.name}] ASR worker initialized")
        except Exception as e:
            print(f"[{self.name}] Warning: ASR worker init failed: {e}")
            self.asr_worker = None

        # 异步线程池
        self._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="asr_worker")
        print(f"[{self.name}] Async ASR thread pool initialized")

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
                    blocksize=self._vad_frame_size,
                    callback=callback,
                )
                self._stream.start()
                print(f"[{self.name}] Microphone stream started (sr={self.sample_rate}, blocksize={self._vad_frame_size})")
            except Exception as e:
                print(f"[{self.name}] Microphone init failed: {e}")
                self.use_mock = True

    def process(self):
        """
        处理逻辑（循环调用）
        WebRTC VAD 检测 → 积累语音帧 → 静音切分 → 异步 ASR
        """
        if self.use_mock:
            time.sleep(1)
            return

        if self._audio_q is None:
            time.sleep(0.1)
            return

        try:
            chunk = self._audio_q.get(timeout=0.2)
            audio = chunk.reshape(-1)

            # AEC 回声消除：TTS 播放期间丢弃所有麦克风帧
            if self._tts_playing.is_set():
                return

            # WebRTC VAD 检测（唯一 VAD 引擎）
            is_speech = self._detect_speech(audio)

            if is_speech:
                if not self._in_speech:
                    self._in_speech = True
                    self._speech_chunks = []
                    self._silence_frames = 0
                    self._speech_frames = 0
                    print(f"[{self.name}] [VAD] Speech started")

                self._speech_chunks.append(chunk)
                self._silence_frames = 0
                self._speech_frames += 1

                # 检查是否超过最大时长
                speech_sec = self._speech_frames * (self._vad_frame_size / self.sample_rate)
                if speech_sec > self.max_speech_duration:
                    print(f"[{self.name}] [WARN] Max speech duration reached, processing...")
                    self._process_speech_segment()
                    self._in_speech = False

                return

            # 不是语音
            if not self._in_speech:
                return

            # 在语音中但当前帧是静音，继续积累尾部静音
            self._speech_chunks.append(chunk)
            self._silence_frames += 1
            self._speech_frames += 1

            # 计算静音时长
            silence_sec = self._silence_frames * (self._vad_frame_size / self.sample_rate)

            # 静音未达到阈值，继续等待
            if silence_sec < self.silence_threshold:
                return

            # 静音达到阈值，处理语音片段
            self._process_speech_segment()
            self._in_speech = False

        except Exception as e:
            if isinstance(e, queue.Empty):
                return
            print(f"[{self.name}] Error in process: {e}")

    def _detect_speech(self, audio: np.ndarray) -> bool:
        """
        WebRTC VAD 语音检测（唯一 VAD 方法）

        Args:
            audio: float32 音频数据，长度应等于 _vad_frame_size

        Returns:
            是否为语音
        """
        try:
            # float32 → int16 PCM
            audio_int16 = (audio * 32767).astype(np.int16)

            frame_size = self._vad_frame_size

            # 帧大小调整
            if len(audio_int16) < frame_size:
                audio_int16 = np.pad(audio_int16, (0, frame_size - len(audio_int16)), 'constant')
            elif len(audio_int16) > frame_size:
                audio_int16 = audio_int16[:frame_size]

            pcm_data = audio_int16.tobytes()
            return self._vad.is_speech(pcm_data, self.sample_rate)

        except Exception:
            return False

    def _process_speech_segment(self):
        """
        处理语音片段（异步 ASR 转写）
        """
        # 合并语音块
        segment = np.concatenate(self._speech_chunks, axis=0).reshape(-1).astype(np.float32)
        self._speech_chunks = []

        # 计算语音时长
        speech_sec = len(segment) / float(self.sample_rate)

        # 过滤太短的片段
        if speech_sec < self.min_speech_duration:
            print(f"[{self.name}] [SKIP] Speech too short ({speech_sec:.2f}s), skipping")
            return

        print(f"[{self.name}] [ASR] Processing speech segment ({speech_sec:.2f}s)")

        # 异步执行 ASR
        if self._executor:
            self._executor.submit(self._async_transcribe_and_send, segment)
        elif self.asr_worker:
            # 同步回退
            text = self._transcribe(segment)
            if text:
                self._send_if_new(text)

    def _async_transcribe_and_send(self, segment: np.ndarray):
        """异步转写并发送事件"""
        try:
            text = self._transcribe(segment)
            if text:
                self._send_if_new(text)
            else:
                print(f"[{self.name}] [ASR] No text recognized")
        except Exception as e:
            print(f"[{self.name}] ASR error: {e}")

    def _transcribe(self, audio_segment) -> str:
        """
        语音转写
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

    def _send_if_new(self, text: str):
        """
        去重检查后发送事件。
        如果最近已经发送过相同文本，则跳过。
        """
        text_hash = hashlib.md5(text.encode()).hexdigest()
        if text_hash in self._recent_hashes:
            print(f"[{self.name}] [DEDUP] Skipping duplicate: {text}")
            return

        self._recent_hashes.append(text_hash)
        if len(self._recent_hashes) > self._max_recent_hashes:
            self._recent_hashes.pop(0)

        event = create_speech_event(text=text, is_final=True)
        self.send_event(event)
        print(f"[{self.name}] [ASR] Sent: {text}")

    def transcribe_text(self, text: str):
        """外部调用：直接发送文本"""
        self._send_if_new(text)

    def cleanup(self):
        """清理资源"""
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass

        if self._executor:
            try:
                self._executor.shutdown(wait=False, cancel_futures=True)
                print(f"[{self.name}] Thread pool shutdown")
            except Exception:
                pass

        print(f"[{self.name}] Resources cleaned up")


# 模拟Audio Pipeline（用于没有麦克风的情况）
class MockAudioPipeline(EventProducer):
    """模拟Audio Pipeline，用于测试和演示"""

    def __init__(self, event_bus):
        super().__init__(event_bus, name="MockAudioPipeline")

    def initialize(self):
        print(f"[{self.name}] Mock audio pipeline initialized")

    def process(self):
        time.sleep(1)

    def simulate_speech(self, text: str):
        event = create_speech_event(text=text, is_final=True)
        self.send_event(event)
        print(f"[{self.name}] [ASR] Simulated speech: {text}")

    def cleanup(self):
        print(f"[{self.name}] Mock audio pipeline cleaned up")
