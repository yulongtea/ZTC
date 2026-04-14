#!/bin/bash

# 智护长伴 - 部署脚本

echo "=========================================="
echo "智护长伴 - 端侧康养智能体"
echo "部署脚本"
echo "=========================================="

# 颜色定义
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 检查Python版本
check_python() {
    echo -e "\n${YELLOW}检查Python环境...${NC}"
    if command -v python3 &> /dev/null; then
        PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
        echo -e "${GREEN}✓ Python版本: $PYTHON_VERSION${NC}"
        return 0
    else
        echo -e "${RED}✗ 未找到Python3${NC}"
        return 1
    fi
}

# 检查Conda
check_conda() {
    echo -e "\n${YELLOW}检查Conda环境...${NC}"
    if command -v conda &> /dev/null; then
        echo -e "${GREEN}✓ Conda已安装${NC}"
        conda env list
        return 0
    else
        echo -e "${YELLOW}⚠ Conda未找到，将使用系统Python${NC}"
        return 1
    fi
}

# 创建虚拟环境
create_venv() {
    echo -e "\n${YELLOW}创建虚拟环境...${NC}"

    if command -v conda &> /dev/null; then
        echo "使用Conda创建环境..."
        conda create -n ZTC_py_base python=3.10 -y
        conda activate ZTC_py_base
    else
        echo "使用venv创建环境..."
        python3 -m venv ZTC_py_base
        source ZTC_py_base/bin/activate
    fi

    echo -e "${GREEN}✓ 虚拟环境创建成功${NC}"
}

# 安装依赖
install_dependencies() {
    echo -e "\n${YELLOW}安装依赖包...${NC}"

    if [ -f "requirements.txt" ]; then
        pip install -r requirements.txt

        if [ $? -eq 0 ]; then
            echo -e "${GREEN}✓ 依赖安装成功${NC}"
        else
            echo -e "${RED}✗ 依赖安装失败${NC}"
            echo "尝试使用conda安装..."
            conda install -c conda-forge llama-cpp-python hnswlib -y
        fi
    else
        echo -e "${RED}✗ 未找到requirements.txt${NC}"
        return 1
    fi
}

# 创建目录结构
create_directories() {
    echo -e "\n${YELLOW}创建目录结构...${NC}"

    mkdir -p algorithm/aslive_api/static
    mkdir -p algorithm/pipelines
    mkdir -p algorithm/agent
    mkdir -p data
    mkdir -p models

    echo -e "${GREEN}✓ 目录结构创建完成${NC}"
}

# 检查模型文件
check_models() {
    echo -e "\n${YELLOW}检查模型文件...${NC}"

    MODELS_DIR="models"
    REQUIRED_MODELS=(
        "qwen3-0.6b-instruct-q4_k_m.gguf"
        "yolov8n-pose.onnx"
        "sensevoice-small-onnx-quant/model_quant.onnx"
        "Kokoro-82M-v1.0-ONNX/model_quantized.onnx"
        "bge-small-zh-v1.5/model_quantized.onnx"
    )

    MISSING_MODELS=()

    for model in "${REQUIRED_MODELS[@]}"; do
        if [ -f "$MODELS_DIR/$model" ]; then
            echo -e "${GREEN}✓ $model${NC}"
        else
            echo -e "${RED}✗ $model (未找到)${NC}"
            MISSING_MODELS+=("$model")
        fi
    done

    if [ ${#MISSING_MODELS[@]} -gt 0 ]; then
        echo -e "\n${YELLOW}⚠ 缺少${#MISSING_MODELS[@]}个模型文件${NC}"
        echo "可以使用 --use-mock 参数运行模拟模式"
        return 1
    else
        echo -e "${GREEN}✓ 所有模型文件齐全${NC}"
        return 0
    fi
}

# 初始化数据库
init_database() {
    echo -e "\n${YELLOW}初始化数据库...${NC}"

    python -c "from algorithm.agent import get_database; db = get_database(); print('数据库初始化成功')"

    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ 数据库初始化完成${NC}"
    else
        echo -e "${RED}✗ 数据库初始化失败${NC}"
        return 1
    fi
}

# 运行测试
run_tests() {
    echo -e "\n${YELLOW}运行测试...${NC}"

    python algorithm/main.py --mode demo --use-mock

    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ 测试通过${NC}"
    else
        echo -e "${RED}✗ 测试失败${NC}"
        return 1
    fi
}

# 启动服务
start_service() {
    echo -e "\n${YELLOW}启动服务...${NC}"

    if check_models; then
        echo "使用完整模式启动..."
        python algorithm/main.py --mode web
    else
        echo "使用模拟模式启动..."
        python algorithm/main.py --mode web --use-mock
    fi
}

# 构建Docker镜像
build_docker() {
    echo -e "\n${YELLOW}构建Docker镜像...${NC}"

    if command -v docker &> /dev/null; then
        docker build -t elderly-care-agent .

        if [ $? -eq 0 ]; then
            echo -e "${GREEN}✓ Docker镜像构建成功${NC}"
            echo "运行镜像: docker run -p 8000:8000 elderly-care-agent"
        else
            echo -e "${RED}✗ Docker镜像构建失败${NC}"
            return 1
        fi
    else
        echo -e "${RED}✗ Docker未安装${NC}"
        return 1
    fi
}

# 主菜单
show_menu() {
    echo -e "\n${YELLOW}请选择操作:${NC}"
    echo "1. 完整部署（推荐）"
    echo "2. 快速部署（使用模拟模式）"
    echo "3. 仅检查环境"
    echo "4. 运行测试"
    echo "5. 启动Web服务"
    echo "6. 构建Docker镜像"
    echo "7. 退出"

    read -p "请输入选项 [1-7]: " choice

    case $choice in
        1)
            check_python
            check_conda
            create_venv
            install_dependencies
            create_directories
            check_models
            init_database
            run_tests
            start_service
            ;;
        2)
            check_python
            install_dependencies
            create_directories
            init_database
            echo -e "${GREEN}✓ 快速部署完成，使用模拟模式${NC}"
            start_service
            ;;
        3)
            check_python
            check_conda
            check_models
            ;;
        4)
            run_tests
            ;;
        5)
            start_service
            ;;
        6)
            build_docker
            ;;
        7)
            echo "退出"
            exit 0
            ;;
        *)
            echo -e "${RED}无效选项${NC}"
            exit 1
            ;;
    esac
}

# 主函数
main() {
    # 检查是否在项目根目录
    if [ ! -f "requirements.txt" ]; then
        echo -e "${RED}✗ 请在项目根目录运行此脚本${NC}"
        exit 1
    fi

    # 显示菜单
    show_menu
}

# 运行主函数
main
