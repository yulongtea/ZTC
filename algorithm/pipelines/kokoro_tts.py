import io
import os
import wave
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class KokoroTTS:
    model_path: str = "models/Kokoro-82M-v1.0-ONNX/model_quantized.onnx"

    def __post_init__(self):
        self._session = None

    def available(self) -> bool:
        return os.path.exists(self.model_path)

    def _load(self):
        if self._session is None:
            import onnxruntime as ort
            self._session = ort.InferenceSession(self.model_path, providers=["CPUExecutionProvider"])

    def synthesize(self, text: str, sample_rate: int = 24000) -> Optional[bytes]:
        if not self.available():
            return None
        try:
            self._load()
        except Exception:
            return None

        try:
            max_tokens = 510
            raw = [int(ord(c) % 160) + 1 for c in text[:max_tokens]]
            input_ids = np.array([[0, *raw, 0]], dtype=np.int64)
            style = np.zeros((1, 256), dtype=np.float32)
            speed = np.ones((1,), dtype=np.float32)

            outputs = self._session.run(None, {"input_ids": input_ids, "style": style, "speed": speed})
            audio = outputs[0] if isinstance(outputs, (list, tuple)) else outputs
            if hasattr(audio, "flatten"):
                audio = audio.flatten()
            audio = audio.astype(np.float32)
            audio = audio / np.max(np.abs(audio) + 1e-8)
            audio = (audio * 32767).astype(np.int16)
        except Exception:
            return None

        with io.BytesIO() as wav_buffer:
            with wave.open(wav_buffer, "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio.tobytes())
            return wav_buffer.getvalue()

