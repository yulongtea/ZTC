import multiprocessing
from dataclasses import dataclass, field
from typing import Optional

from .event_bus import EventBus


@dataclass
class EventRuntime:
    event_bus: EventBus
    ui_queue: multiprocessing.Queue
    tts_playing: multiprocessing.Event = field(default_factory=multiprocessing.Event)
    video_pipeline: Optional[object] = None
    audio_pipeline: Optional[object] = None
    agent_pipeline: Optional[object] = None

    @classmethod
    def create(cls) -> "EventRuntime":
        return cls(
            event_bus=EventBus(),
            ui_queue=multiprocessing.Queue(),
            tts_playing=multiprocessing.Event(),
        )

    def start(
        self,
        video_source: int = 0,
        fps: int = 10,
        use_mock_audio: bool = False,
        use_mock_video: bool = False,
    ):
        from algorithm.producers.video_pipeline import VideoPipeline, MockVideoPipeline
        from algorithm.producers.audio_pipeline import AudioPipeline, MockAudioPipeline
        from algorithm.consumers.agent_pipeline import AgentPipeline

        self.video_pipeline = MockVideoPipeline(self.event_bus) if use_mock_video else VideoPipeline(self.event_bus, fps=fps, video_source=video_source)
        self.audio_pipeline = MockAudioPipeline(self.event_bus) if use_mock_audio else AudioPipeline(self.event_bus, use_mock=False)

        # 将 AEC 事件注入到 AudioPipeline
        if hasattr(self.audio_pipeline, '_tts_playing'):
            self.audio_pipeline._tts_playing = self.tts_playing

        # 将 AEC 事件传给 AgentPipeline，使其在 TTS 前后通知
        self.agent_pipeline = AgentPipeline(
            self.event_bus,
            ui_queue=self.ui_queue,
            tts_playing=self.tts_playing,
        )

        self.video_pipeline.start()
        self.audio_pipeline.start()
        self.agent_pipeline.start()

    def stop(self):
        for p in [self.video_pipeline, self.audio_pipeline, self.agent_pipeline]:
            if p is None:
                continue
            try:
                p.stop()
            except Exception:
                pass
