# 智护长伴 - Docker镜像
# 使用Python 3.10基础镜像
FROM python:3.10-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装Python依赖
RUN pip install --no-cache-dir -r requirements.txt

# 如果使用conda安装需要编译的包
# RUN conda install -c conda-forge llama-cpp-python hnswlib

# 复制项目文件
COPY algorithm/ /app/algorithm/
COPY data/ /app/data/

# 创建必要的目录
RUN mkdir -p /app/models /app/data

# 设置环境变量
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# 暴露端口
EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"

# 启动命令
CMD ["python", "algorithm/main.py", "--mode", "web", "--use-mock"]
