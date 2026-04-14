"""
Video Pipeline - 视觉感知流水线
继承EventProducer，持续抽帧并检测跌倒/久坐/喝水等行为
"""
import time
from pathlib import Path
import sys

# 添加项目路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from algorithm.core.base_pipeline import EventProducer
from algorithm.core.event_packet import EventPacket, create_video_event


class VideoPipeline(EventProducer):
    """
    视觉感知流水线

    功能：
    1. 持续10 FPS抽帧
    2. YOLOv8检测人体姿态
    3. 分析行为（跌倒/久坐/喝水）
    4. 发送标准事件包到Event Bus
    """

    def __init__(self, event_bus, fps: int = 10, video_source: int = 0):
        """
        初始化Video Pipeline

        Args:
            event_bus: 事件总线
            fps: 抽帧频率（默认10 FPS）
            video_source: 视频源（摄像头索引或视频文件路径）
        """
        super().__init__(event_bus, name="VideoPipeline")
        self.fps = fps
        self.video_source = video_source
        self.frame_interval = 1.0 / fps
        self.cap = None

        # 跌倒检测器（复用现有代码）
        self.fall_detector = None

        # 久坐检测
        self.last_movement_time = time.time()
        self.sitting_threshold_seconds = 3600  # 1小时

        # 喝水检测标志
        self.drinking_reminder_sent = False

    def _init_fall_detector(self):
        """初始化跌倒检测器"""
        try:
            from algorithm.pipelines.video_worker import get_fall_detector
            self.fall_detector = get_fall_detector()
            print("[VideoPipeline] Fall detector initialized")
        except Exception as e:
            print(f"[VideoPipeline] Warning: Could not init fall detector: {e}")
            self.fall_detector = None

    def initialize(self):
        """初始化资源"""
        print(f"[{self.name}] Video source: {self.video_source}")
        print(f"[{self.name}] Target FPS: {self.fps}")
        self._init_fall_detector()
        try:
            import cv2
            self.cap = cv2.VideoCapture(self.video_source)
            if not self.cap.isOpened():
                self.cap.release()
                self.cap = None
        except Exception as e:
            print(f"[{self.name}] VideoCapture init failed: {e}")
            self.cap = None

    def process(self):
        """处理逻辑（循环调用）"""
        try:
            # 1. 获取帧
            frame = self._get_frame()
            if frame is None:
                time.sleep(0.1)
                return

            # 2. 检测跌倒
            if self.fall_detector:
                fall_result = self._detect_fall(frame)

                if fall_result['fall_detected']:
                    # 发送高危事件
                    event = create_video_event(
                        action='fall_detected',
                        priority='high',
                        confidence=fall_result['confidence'],
                        location='living_room'
                    )
                    self.send_event(event)
                    print(f"[{self.name}] ⚠️ FALL DETECTED! Confidence: {fall_result['confidence']:.2f}")

            # 3. 检测久坐
            self._check_sitting_duration()

            # 4. 控制帧率
            time.sleep(self.frame_interval)

        except Exception as e:
            print(f"[{self.name}] Error in process: {e}")

    def _get_frame(self):
        """获取视频帧"""
        if self.cap is None:
            return None

        ret, frame = self.cap.read()

        return frame if ret else None

    def _detect_fall(self, frame) -> dict:
        """
        检测跌倒

        Args:
            frame: 视频帧

        Returns:
            {'fall_detected': bool, 'confidence': float}
        """
        if self.fall_detector is None:
            return {'fall_detected': False, 'confidence': 0.0}

        try:
            # 使用现有的跌倒检测器
            result = self.fall_detector._detect_fall(frame)
            return {
                'fall_detected': result['fall_detected'],
                'confidence': result['confidence']
            }
        except Exception as e:
            print(f"[{self.name}] Fall detection error: {e}")
            return {'fall_detected': False, 'confidence': 0.0}

    def _check_sitting_duration(self):
        """检查久坐状态"""
        current_time = time.time()
        sitting_duration = current_time - self.last_movement_time

        # 每小时检查一次
        if sitting_duration >= self.sitting_threshold_seconds:
            duration_minutes = int(sitting_duration / 60)

            # 发送久坐提醒事件
            event = create_video_event(
                action='sitting_too_long',
                priority='low',
                duration_minutes=duration_minutes
            )
            self.send_event(event)
            print(f"[{self.name}] 🪑 Sitting too long: {duration_minutes} minutes")

            # 重置计时器
            self.last_movement_time = current_time

    def simulate_drinking_reminder(self):
        """模拟喝水提醒（可由外部调用）"""
        event = create_video_event(
            action='need_drink',
            priority='low'
        )
        self.send_event(event)
        print(f"[{self.name}] 💧 Drinking reminder sent")

    def cleanup(self):
        """清理资源"""
        if self.fall_detector:
            self.fall_detector.stop()
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
        print(f"[{self.name}] Resources cleaned up")


# 模拟Video Pipeline（用于没有摄像头的情况）
class MockVideoPipeline(EventProducer):
    """
    模拟Video Pipeline

    用于测试和演示，不需要真实的摄像头
    """

    def __init__(self, event_bus):
        super().__init__(event_bus, name="MockVideoPipeline")
        self.tick_count = 0

    def initialize(self):
        """初始化"""
        print(f"[{self.name}] Mock video pipeline initialized")

    def process(self):
        """模拟处理"""
        self.tick_count += 1

        # 每100 ticks发送一次正常状态
        if self.tick_count % 100 == 0:
            # 发送正常状态事件（可选）
            pass

        # 模拟久坐提醒（每600 ticks = 1分钟）
        if self.tick_count % 600 == 0 and self.tick_count > 0:
            event = create_video_event(
                action='sitting_too_long',
                priority='low',
                duration_minutes=int(self.tick_count / 600)
            )
            self.send_event(event)
            print(f"[{self.name}] 🪑 Simulated sitting reminder")

        time.sleep(0.1)  # 模拟帧率

    def simulate_fall(self):
        """模拟跌倒检测（外部调用）"""
        event = create_video_event(
            action='fall_detected',
            priority='high',
            confidence=0.95,
            location='living_room'
        )
        self.send_event(event)
        print(f"[{self.name}] ⚠️ Simulated fall detection")

    def simulate_drinking_reminder(self):
        """模拟喝水提醒"""
        event = create_video_event(
            action='need_drink',
            priority='low'
        )
        self.send_event(event)
        print(f"[{self.name}] 💧 Simulated drinking reminder")

    def cleanup(self):
        """清理"""
        print(f"[{self.name}] Mock video pipeline cleaned up")
