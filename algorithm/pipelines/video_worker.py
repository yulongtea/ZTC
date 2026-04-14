"""
视频流水线模块
使用YOLOv8n-pose模型实现实时跌倒检测
"""
try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    print("Warning: opencv-python not installed, fall detection will be disabled")

import numpy as np
import threading
import time
import os
from glob import glob
from typing import Optional, Dict, List, Tuple
import queue


class FallDetectionWorker:
    """跌倒检测工作线程"""

    def __init__(self, model_path: str = "models/yolov8n-pose.onnx"):
        """
        初始化跌倒检测器

        Args:
            model_path: YOLOv8n-pose ONNX模型路径
        """
        self.model_path = self._resolve_model_path(model_path)
        self.session = None
        self.is_running = False
        self.frame_queue = queue.Queue(maxsize=30)  # 30帧缓冲
        self.result_queue = queue.Queue(maxsize=10)

        # 跌倒检测阈值
        self.fall_threshold = 0.6  # 纵横比阈值
        self.confidence_threshold = 0.5

        # 加载模型
        self._load_model()

    def _resolve_model_path(self, model_path: str) -> str:
        # 获取项目根目录
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        candidates = [
            model_path,
            os.path.join(project_root, "models/yolov8n-pose.onnx"),
            "models/yolov8n-pose.onnx",
            "../models/yolov8n-pose.onnx"
        ]

        for path in candidates:
            if path and os.path.exists(path):
                print(f"Found YOLO model: {path}")
                return path

        # 搜索所有YOLO模型
        search_patterns = [
            os.path.join(project_root, "models/**/*yolov8*pose*.onnx"),
            "models/**/*yolov8*pose*.onnx",
            "../models/*yolov8*pose*.onnx"
        ]

        for pattern in search_patterns:
            yolo_candidates = sorted(glob(pattern, recursive=True))
            if yolo_candidates:
                print(f"Found YOLO model via search: {yolo_candidates[0]}")
                return yolo_candidates[0]

        print(f"Warning: YOLO model not found, using default path: {model_path}")
        return model_path

    def _load_model(self):
        """加载ONNX模型"""
        if not CV2_AVAILABLE:
            print("OpenCV未安装，跳过跌倒检测模型加载")
            return

        try:
            import onnxruntime as ort
            self.session = ort.InferenceSession(
                self.model_path,
                providers=['CPUExecutionProvider']
            )
            print("跌倒检测模型加载成功")
        except Exception as e:
            print(f"模型加载失败: {e}")
            print("跌倒检测功能将不可用")

    def start(self, video_source: int = 0):
        """
        启动跌倒检测线程

        Args:
            video_source: 视频源（摄像头索引或视频文件路径）
        """
        if not self.session:
            print("模型未加载，无法启动跌倒检测")
            return

        self.is_running = True
        self.thread = threading.Thread(
            target=self._process_video,
            args=(video_source,),
            daemon=True
        )
        self.thread.start()
        print("跌倒检测已启动")

    def stop(self):
        """停止跌倒检测"""
        self.is_running = False
        if hasattr(self, 'thread'):
            self.thread.join(timeout=2)
        print("跌倒检测已停止")

    def _process_video(self, video_source):
        """处理视频流"""
        if not CV2_AVAILABLE:
            print("OpenCV未安装，无法处理视频流")
            return

        cap = cv2.VideoCapture(video_source)

        if not cap.isOpened():
            print(f"无法打开视频源: {video_source}")
            return

        try:
            while self.is_running:
                ret, frame = cap.read()
                if not ret:
                    break

                # 检测跌倒
                result = self._detect_fall(frame)

                # 将结果放入队列
                if not self.result_queue.full():
                    self.result_queue.put(result)

                # 控制帧率
                time.sleep(0.033)  # ~30fps

        finally:
            cap.release()

    def _detect_fall(self, frame: np.ndarray) -> Dict:
        """
        检测单帧中的跌倒

        Args:
            frame: 视频帧

        Returns:
            检测结果字典
        """
        try:
            # 预处理
            input_tensor = self._preprocess(frame)

            # 推理
            input_name = self.session.get_inputs()[0].name
            outputs = self.session.run(None, {input_name: input_tensor})

            # 后处理
            poses = self._postprocess(outputs, frame.shape)

            # 分析是否跌倒
            fall_detected = False
            fall_confidence = 0.0

            if poses:
                fall_detected, fall_confidence = self._analyze_fall(poses[0])

            return {
                'fall_detected': fall_detected,
                'confidence': fall_confidence,
                'timestamp': time.time(),
                'pose': poses[0] if poses else None
            }

        except Exception as e:
            print(f"跌倒检测错误: {e}")
            return {
                'fall_detected': False,
                'confidence': 0.0,
                'timestamp': time.time(),
                'pose': None
            }

    def _preprocess(self, frame: np.ndarray) -> np.ndarray:
        """预处理图像"""
        # 调整大小到模型输入尺寸
        input_size = 640
        resized = cv2.resize(frame, (input_size, input_size))

        # 归一化
        normalized = resized.astype(np.float32) / 255.0

        # 转换为CHW格式
        transposed = normalized.transpose(2, 0, 1)

        # 添加batch维度
        batched = np.expand_dims(transposed, axis=0)

        return batched

    def _postprocess(self, outputs: np.ndarray,
                    original_shape: Tuple) -> List[np.ndarray]:
        """
        后处理输出，提取人体姿态关键点

        Args:
            outputs: 模型输出
            original_shape: 原始图像形状

        Returns:
            关键点列表
        """
        # 这里简化处理，实际需要根据YOLOv8-pose的输出格式解析
        # YOLOv8-pose输出格式：[batch, 56, 8400] (56 = 4 bbox + 1 confidence + 51 keypoints)
        output = outputs[0]

        # 过滤低置信度检测
        conf_mask = output[4] > self.confidence_threshold
        detections = output[:, conf_mask]

        poses = []
        for detection in detections.T:
            # 提取关键点
            keypoints = detection[5:].reshape(-1, 3)  # [17, 3] (x, y, confidence)
            poses.append(keypoints)

        return poses

    def _analyze_fall(self, pose: np.ndarray) -> Tuple[bool, float]:
        """
        分析姿态判断是否跌倒

        Args:
            pose: 人体关键点 [17, 3]

        Returns:
            (是否跌倒, 置信度)
        """
        # 过滤低置信度的关键点
        valid_keypoints = pose[pose[:, 2] > 0.3]

        if len(valid_keypoints) < 5:
            return False, 0.0

        # 计算边界框
        x_coords = valid_keypoints[:, 0]
        y_coords = valid_keypoints[:, 1]

        x_min, x_max = x_coords.min(), x_coords.max()
        y_min, y_max = y_coords.min(), y_coords.max()

        width = x_max - x_min
        height = y_max - y_min

        # 计算纵横比
        if height == 0:
            return False, 0.0

        aspect_ratio = width / height

        # 如果纵横比大于阈值，认为是跌倒（人躺着）
        if aspect_ratio > self.fall_threshold:
            # 计算置信度（基于关键点数量和纵横比）
            confidence = min(1.0, aspect_ratio * len(valid_keypoints) / 17)
            return True, confidence

        return False, 0.0

    def get_latest_result(self) -> Optional[Dict]:
        """获取最新的检测结果"""
        try:
            return self.result_queue.get_nowait()
        except queue.Empty:
            return None

    def is_fall_detected(self) -> bool:
        """快速检查是否检测到跌倒"""
        result = self.get_latest_result()
        return result['fall_detected'] if result else False


# 便捷函数：创建全局跌倒检测实例
_fall_detector_instance = None

def get_fall_detector() -> FallDetectionWorker:
    """获取全局跌倒检测实例"""
    global _fall_detector_instance
    if _fall_detector_instance is None:
        _fall_detector_instance = FallDetectionWorker()
    return _fall_detector_instance


# 模拟跌倒检测器（用于没有摄像头的情况）
class MockFallDetector:
    """模拟跌倒检测器，用于测试"""

    def __init__(self):
        self.is_running = False
        self.fall_simulation_active = False

    def start(self, video_source=None):
        """启动模拟检测"""
        self.is_running = True
        print("模拟跌倒检测已启动")

    def stop(self):
        """停止模拟检测"""
        self.is_running = False
        print("模拟跌倒检测已停止")

    def is_fall_detected(self) -> bool:
        """检查是否检测到跌倒"""
        return self.fall_simulation_active

    def simulate_fall(self, detected: bool):
        """模拟跌倒状态"""
        self.fall_simulation_active = detected
        if detected:
            print("警告：模拟跌倒检测触发！")


def create_mock_detector() -> MockFallDetector:
    """创建模拟检测器"""
    return MockFallDetector()
