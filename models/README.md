# Models Directory

这个目录用于存放AI模型文件。

## 当前已部署模型

### 1. Qwen3-0.6B-Instruct (主控大脑)
- **文件名**: `qwen3-0.6b-q4_k_m.gguf`
- **大小**: ~480MB
- **用途**: 自然语言理解和对话生成
- **状态**: ✅ 已部署
- **格式**: GGUF INT4量化

### 2. YOLOv8n-pose (跌倒检测)
- **文件名**: `yolov8n-pose.onnx`
- **大小**: ~13MB
- **用途**: 实时跌倒检测
- **状态**: ✅ 已部署
- **格式**: ONNX

### 3. SenseVoice-Small (语音识别) 🆕
- **路径**: `sensevoice-small-onnx-quant/`
- **大小**: ~240MB
- **用途**: 中文语音识别 (ASR)
- **状态**: ✅ 已部署
- **格式**: ONNX量化
- **包含文件**:
  - `model_quant.onnx` - 模型文件
  - `config.yaml` - 配置文件
  - `tokens.txt` - 词汇表
  - `tokenizer.vocab` - 分词器
  - `chn_jpn_yue_eng_ko_spectok.bpe.model` - BPE模型
  - `am.mvn` - CMVN统计文件

### 4. Kokoro-82M (语音合成)
- **路径**: `Kokoro-82M-v1.0-ONNX/`
- **大小**: ~100MB
- **用途**: 文字转语音 (TTS)
- **状态**: ✅ 已部署
- **格式**: ONNX量化
- **包含文件**:
  - `model_quantized.onnx` - 模型文件
  - `config.json` - 配置文件
  - `tokenizer.json` - 分词器配置

### 5. BGE-small-zh-v1.5 (向量嵌入)
- **路径**: `bge-small-zh-v1.5/`
- **大小**: ~100MB
- **用途**: 语义搜索和向量检索
- **状态**: ✅ 已部署
- **格式**: ONNX量化

## 模型总览

| 模型 | 大小 | 状态 | 优先级 | 说明 |
|------|------|------|--------|------|
| Qwen3-0.6B | 480MB | ✅ | ⭐⭐⭐ | AI对话核心 |
| YOLOv8n-pose | 13MB | ✅ | ⭐⭐ | 跌倒检测 |
| SenseVoice | 240MB | ✅ | ⭐⭐⭐ | 中文语音识别 |
| Kokoro | 100MB | ✅ | ⭐⭐ | 语音合成 |
| BGE-small | 100MB | ✅ | ⭐ | 语义搜索 |
| **总计** | **~933MB** | | | |