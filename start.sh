#!/bin/bash

echo "Starting Whale Signal Bot..."
echo "Environment: $RAILWAY_ENVIRONMENT"
echo "Python version: $(python --version)"

# 创建日志目录
mkdir -p logs

# 安装依赖
pip install -r requirements.txt

# 启动应用
python main.py --mode start
