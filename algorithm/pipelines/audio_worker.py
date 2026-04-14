"""
音频流水线模块
集成SenseVoice语音识别和Kokoro TTS语音合成
"""
import numpy as np
import io
import wave
import os
from glob import glob
from typing import Optional, Dict
import queue


class AudioPipeline:
    """音频处理流水线，包含ASR和TTS"""

    def __init__(self,
                 asr_model_path: str = "models/sensevoice-small-onnx-quant/model_quant.onnx",
                 tts_model_path: str = "models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx"):
        """
        初始化音频流水线

        Args:
            asr_model_path: ASR模型路径 (SenseVoice)
            tts_model_path: Kokoro TTS模型路径
        """
        self.asr_model_path = self._resolve_asr_model_path(asr_model_path)
        self.tts_model_path = self._resolve_tts_model_path(tts_model_path)

        self.asr_session = None
        self.tts_session = None

        self.audio_queue = queue.Queue(maxsize=100)

        # 加载模型
        self._load_models()

    def _resolve_asr_model_path(self, asr_model_path: str) -> str:
        # 获取项目根目录
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        candidates = [
            asr_model_path,
            os.path.join(project_root, "models/sensevoice-small-onnx-quant/model_quant.onnx"),
            "models/sensevoice-small-onnx-quant/model_quant.onnx",
            "../models/sensevoice-small-onnx-quant/model_quant.onnx",
        ]

        # 首先检查精确路径
        for path in candidates:
            if path and os.path.exists(path):
                print(f"Found ASR model: {path}")
                return path

        # 搜索所有ASR模型
        search_patterns = [
            os.path.join(project_root, "models/*sensevoice*/**/*.onnx"),
            "models/*sensevoice*/**/*.onnx",
            "../models/*sensevoice*/**/*.onnx",
        ]

        for pattern in search_patterns:
            asr_candidates = sorted(glob(pattern, recursive=True))
            if asr_candidates:
                print(f"Found ASR model via search: {asr_candidates[0]}")
                return asr_candidates[0]

        print(f"Warning: ASR model not found, using default path: {asr_model_path}")
        return asr_model_path

    def _resolve_tts_model_path(self, tts_model_path: str) -> str:
        # 获取项目根目录
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        candidates = [
            tts_model_path,
            os.path.join(project_root, "models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx"),
            os.path.join(project_root, "models/kokoro-tts.onnx"),
            "models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx",
            "models/kokoro-tts.onnx",
            "../models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx",
            "../models/kokoro-tts.onnx"
        ]

        # 首先检查精确路径
        for path in candidates:
            if path and os.path.exists(path):
                print(f"Found TTS model: {path}")
                return path

        # 搜索所有TTS模型
        search_patterns = [
            os.path.join(project_root, "models/*kokoro*/**/*.onnx"),
            "models/*kokoro*/**/*.onnx",
            "../models/*kokoro*/**/*.onnx"
        ]

        for pattern in search_patterns:
            tts_candidates = sorted(glob(pattern, recursive=True))
            if tts_candidates:
                print(f"Found TTS model via search: {tts_candidates[0]}")
                return tts_candidates[0]

        print(f"Warning: TTS model not found, using default path: {tts_model_path}")
        return tts_model_path

    def _load_models(self):
        """加载ASR和TTS模型"""
        try:
            import onnxruntime as ort

            # 加载ASR模型
            if os.path.exists(self.asr_model_path):
                self.asr_session = True
                print(f"SenseVoice ASR模型已就绪: {self.asr_model_path}")
            else:
                print(f"ASR模型不存在: {self.asr_model_path}")

            # 加载Kokoro TTS模型
            if os.path.exists(self.tts_model_path):
                self.tts_session = ort.InferenceSession(
                    self.tts_model_path,
                    providers=['CPUExecutionProvider']
                )
                print("Kokoro TTS模型加载成功")
            else:
                print(f"TTS模型不存在: {self.tts_model_path}")

        except Exception as e:
            print(f"音频模型加载失败: {e}")

    def transcribe(self, audio_data: np.ndarray,
                   sample_rate: int = 16000) -> Dict[str, any]:
        """
        将音频转录为文本（ASR）

        Args:
            audio_data: 音频数据（numpy数组）
            sample_rate: 采样率

        Returns:
            包含转录文本和元数据的字典
        """
        if not self.asr_session:
            return {
                'text': '',
                'language': 'zh',
                'error': 'ASR模型未加载'
            }

        try:
            return self._transcribe_sensevoice(audio_data, sample_rate)

        except Exception as e:
            print(f"ASR处理错误: {e}")
            import traceback
            traceback.print_exc()
            return {
                'text': '',
                'language': 'zh',
                'error': str(e)
            }

    def _transcribe_sensevoice(self, audio_data: np.ndarray,
                               sample_rate: int = 16000) -> Dict[str, any]:
        """
        使用SenseVoice模型进行语音识别（使用 funasr-onnx 库）

        Args:
            audio_data: 音频数据
            sample_rate: 采样率

        Returns:
            识别结果
        """
        try:
            from funasr_onnx import SenseVoiceSmall
            from funasr_onnx.utils.postprocess_utils import rich_transcription_postprocess
            import tempfile

            # 获取模型目录
            model_dir = os.path.dirname(self.asr_model_path)

            # 初始化模型（如果还没初始化）
            if not hasattr(self, '_sensevoice_model'):
                self._sensevoice_model = SenseVoiceSmall(
                    model_dir,
                    batch_size=10,
                    quantize=True
                )

            # 保存为临时 WAV 文件
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                temp_path = temp_file.name

            # 重采样到16kHz
            if sample_rate != 16000:
                from scipy import signal
                number_of_samples = round(len(audio_data) * float(16000) / sample_rate)
                audio_data = signal.resample(audio_data, number_of_samples)

            # 归一化
            audio_data = audio_data.astype(np.float32)
            if np.max(np.abs(audio_data)) > 0:
                audio_data = audio_data / np.max(np.abs(audio_data))

            # 写入 WAV
            with wave.open(temp_path, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(16000)
                audio_int16 = (audio_data * 32768).astype(np.int16)
                wav_file.writeframes(audio_int16.tobytes())

            try:
                # 识别
                res = self._sensevoice_model(
                    [temp_path],
                    language="auto",  # 自动检测语言
                    use_itn=True      # 使用逆文本正则化
                )

                # 后处理结果
                if res and len(res) > 0:
                    text = rich_transcription_postprocess(res[0])

                    return {
                        'text': text,
                        'language': 'zh',
                        'confidence': 0.95,
                        'engine': 'sensevoice-onnx'
                    }
                else:
                    return {
                        'text': '',
                        'language': 'zh',
                        'error': 'SenseVoice返回空结果'
                    }

            finally:
                # 删除临时文件
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        except ImportError as e:
            return {
                'text': '',
                'language': 'zh',
                'error': f'缺少 funasr-onnx 库: {str(e)}'
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {
                'text': '',
                'language': 'zh',
                'error': f'SenseVoice推理失败: {str(e)}'
            }

    def synthesize(self, text: str,
                  output_path: Optional[str] = None) -> Optional[bytes]:
        """
        将文本合成为语音（TTS）

        Args:
            text: 要合成的文本
            output_path: 可选的输出文件路径

        Returns:
            音频数据（WAV格式字节），如果失败返回None
        """
        if not self.tts_session:
            print("TTS模型未加载")
            return None

        try:
            # 预处理文本
            tokens = self._preprocess_text(text)

            # TTS推理
            inputs = {'tokens': tokens}
            outputs = self.tts_session.run(None, inputs)

            # 后处理音频
            audio_data = self._postprocess_audio(outputs)

            # 转换为WAV格式
            wav_bytes = self._convert_to_wav(audio_data)

            # 如果需要，保存到文件
            if output_path:
                with open(output_path, 'wb') as f:
                    f.write(wav_bytes)

            return wav_bytes

        except Exception as e:
            print(f"TTS处理错误: {e}")
            return None

    def _preprocess_text(self, text: str) -> np.ndarray:
        """预处理文本"""
        # 简化的文本编码（实际需要分词器）
        # 这里使用字符的Unicode编码作为token
        tokens = [ord(c) for c in text[:500]]  # 限制长度
        return np.array(tokens, dtype=np.int64).reshape(1, -1)

    def _postprocess_audio(self, outputs) -> np.ndarray:
        """后处理TTS输出"""
        # 提取音频数据
        audio = outputs[0] if isinstance(outputs, (list, tuple)) else outputs

        # 确保是一维数组
        if hasattr(audio, 'flatten'):
            audio = audio.flatten()

        # 归一化到16位PCM范围
        audio = audio.astype(np.float32)
        audio = audio / np.max(np.abs(audio) + 1e-8)
        audio = (audio * 32767).astype(np.int16)

        return audio

    def _convert_to_wav(self, audio_data: np.ndarray,
                       sample_rate: int = 22050) -> bytes:
        """将音频数据转换为WAV格式字节"""
        # 创建临时WAV文件
        with io.BytesIO() as wav_buffer:
            with wave.open(wav_buffer, 'wb') as wav_file:
                wav_file.setnchannels(1)  # 单声道
                wav_file.setsampwidth(2)  # 16位
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data.tobytes())

            return wav_buffer.getvalue()

    def process_audio_stream(self, audio_chunk: bytes,
                            sample_rate: int = 16000) -> Optional[str]:
        """
        处理音频流（实时ASR）

        Args:
            audio_chunk: 音频数据块
            sample_rate: 采样率

        Returns:
            转录文本
        """
        try:
            # 将字节转换为numpy数组
            audio_data = np.frombuffer(audio_chunk, dtype=np.int16)
            audio_data = audio_data.astype(np.float32) / 32768.0

            # 转录
            result = self.transcribe(audio_data, sample_rate)

            return result.get('text', '')

        except Exception as e:
            print(f"音频流处理错误: {e}")
            return None


# 模拟音频流水线（用于没有模型的情况）
class MockAudioPipeline:
    """模拟音频流水线，用于测试"""

    def __init__(self):
        print("警告：使用模拟音频流水线 - ASR和TTS功能不可用")
        print("请下载并放置模型文件到 models/ 目录以启用完整功能")

    def transcribe(self, audio_data: np.ndarray,
                   sample_rate: int = 16000) -> Dict[str, any]:
        """模拟ASR - 返回错误"""
        return {
            'text': '',
            'language': 'zh',
            'error': 'ASR模型未加载，请下载SenseVoice模型'
        }

    def synthesize(self, text: str,
                  output_path: Optional[str] = None) -> Optional[bytes]:
        """模拟TTS - 生成静音音频"""
        # 生成1秒的静音音频
        sample_rate = 22050
        duration = 1.0
        n_samples = int(sample_rate * duration)

        audio_data = np.zeros(n_samples, dtype=np.int16)

        # 转换为WAV
        with io.BytesIO() as wav_buffer:
            with wave.open(wav_buffer, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data.tobytes())

            wav_bytes = wav_buffer.getvalue()

        if output_path:
            with open(output_path, 'wb') as f:
                f.write(wav_bytes)

        return wav_bytes

    def process_audio_stream(self, audio_chunk: bytes,
                            sample_rate: int = 16000) -> Optional[str]:
        """模拟音频流处理"""
        return "模拟的语音识别结果"


# 便捷函数
_audio_pipeline_instance = None

def get_audio_pipeline(use_mock: bool = False) -> AudioPipeline:
    """获取音频流水线实例"""
    global _audio_pipeline_instance
    if _audio_pipeline_instance is None:
        if use_mock:
            _audio_pipeline_instance = MockAudioPipeline()
        else:
            _audio_pipeline_instance = AudioPipeline()
    return _audio_pipeline_instance
