@echo off
REM 智护长伴 - Windows部署脚本

echo ==========================================
echo 智护长伴 - 端侧康养智能体
echo Windows部署脚本
echo ==========================================
echo.

REM 检查Python
echo [1/6] 检查Python环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
) else (
    for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYVER=%%i
    echo [成功] Python版本: %PYVER%
)

REM 检查Conda
echo.
echo [2/6] 检查Conda环境...
conda --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [警告] 未找到Conda，将使用系统Python
    set USE_CONDA=0
) else (
    echo [成功] Conda已安装
    set USE_CONDA=1
)

REM 创建或激活虚拟环境
echo.
echo [3/6] 配置虚拟环境...
if %USE_CONDA%==1 (
    echo 使用Conda环境: ZTC_py_base
    conda activate ZTC_py_base
    if %errorlevel% neq 0 (
        echo 环境不存在，正在创建...
        conda create -n ZTC_py_base python=3.10 -y
        conda activate ZTC_py_base
    )
    echo [成功] 虚拟环境已激活
) else (
    echo [提示] 请手动激活您的Python虚拟环境
    pause
)

REM 安装依赖
echo.
echo [4/6] 安装依赖包...
if exist requirements.txt (
    echo 正在安装Python依赖...
    pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [警告] pip安装失败，尝试使用conda...
        conda install -c conda-forge llama-cpp-python hnswlib -y
    )
    echo [成功] 依赖安装完成
) else (
    echo [错误] 未找到requirements.txt
    pause
    exit /b 1
)

REM 创建目录结构
echo.
echo [5/6] 创建目录结构...
if not exist algorithm\aslive_api\static mkdir algorithm\aslive_api\static
if not exist algorithm\pipelines mkdir algorithm\pipelines
if not exist algorithm\agent mkdir algorithm\agent
if not exist data mkdir data
if not exist models mkdir models
echo [成功] 目录结构创建完成

REM 检查模型文件
echo.
echo [6/6] 检查模型文件...
set MODELS_OK=1

if not exist models\qwen3-0.6b-instruct-q4_k_m.gguf (
    if not exist models\qwen3-0.6b-q4_k_m.gguf (
        echo [警告] 未找到 qwen3-0.6b-instruct-q4_k_m.gguf / qwen3-0.6b-q4_k_m.gguf
        set MODELS_OK=0
    )
)
if not exist models\yolov8n-pose.onnx (
    echo [警告] 未找到 yolov8n-pose.onnx
    set MODELS_OK=0
)
if not exist models\sensevoice-small-onnx-quant\model_quant.onnx (
    echo [警告] 未找到 sensevoice-small-onnx-quant\model_quant.onnx
    set MODELS_OK=0
)
if not exist models\kokoro-tts.onnx (
    if not exist models\Kokoro-82M-v1.0-ONNX\model_quantized.onnx (
        echo [警告] 未找到 kokoro-tts.onnx / Kokoro-82M-v1.0-ONNX\model_quantized.onnx
        set MODELS_OK=0
    )
)
if not exist models\bge-micro.onnx (
    if not exist models\bge-small-zh-v1.5\model_quantized.onnx (
        echo [警告] 未找到 bge-micro.onnx / bge-small-zh-v1.5\model_quantized.onnx
        set MODELS_OK=0
    )
)

if %MODELS_OK%==0 (
    echo.
    echo [提示] 缺少部分模型文件，将使用模拟模式运行
    echo [提示] 如需完整功能，请下载模型文件到models目录
    set USE_MOCK=--use-mock
) else (
    echo [成功] 所有模型文件齐全
    set USE_MOCK=
)

echo.
echo ==========================================
echo 部署完成！
echo ==========================================
echo.
echo 启动选项:
echo 1. Web模式 (推荐)
echo 2. 命令行模式
echo 3. 演示模式
echo 4. 退出
echo.

set /p CHOICE="请选择启动模式 [1-4]: "

if "%CHOICE%"=="1" (
    echo.
    echo 启动Web服务器...
    echo 访问地址: http://localhost:8000
    echo.
    python algorithm\main.py --mode web %USE_MOCK%
) else if "%CHOICE%"=="2" (
    echo.
    echo 启动命令行界面...
    echo.
    python algorithm\main.py --mode cli %USE_MOCK%
) else if "%CHOICE%"=="3" (
    echo.
    echo 运行演示模式...
    echo.
    python algorithm\main.py --mode demo %USE_MOCK%
) else (
    echo 退出
    exit /b 0
)

pause
