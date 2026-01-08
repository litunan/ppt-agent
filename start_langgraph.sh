#!/bin/bash
# -*- coding: utf-8 -*-
"""
TrainPPTAgent - LangGraph版本启动脚本
启动基于LangGraph的后端服务和前端开发服务器

Author: TrainPPTAgent Team
Date: 2026-01-08
"""

set -e  # 遇到错误立即退出

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 获取脚本所在目录
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# 日志目录
LOGS_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOGS_DIR"

# 环境名称
CONDA_ENV="trainppt"

# PID文件目录
PIDS_DIR="$SCRIPT_DIR/.pids"
mkdir -p "$PIDS_DIR"

# 打印带颜色的消息
print_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

# 打印横幅
print_banner() {
    echo ""
    echo -e "${GREEN}========================================${NC}"
    echo -e "${GREEN}  🚀 TrainPPTAgent - LangGraph版本${NC}"
    echo -e "${GREEN}========================================${NC}"
    echo ""
}

# 检查conda环境
check_conda_env() {
    print_info "检查 Conda 环境..."
    
    if ! command -v conda &> /dev/null; then
        print_error "未找到 conda 命令"
        exit 1
    fi
    
    # 检查环境是否存在
    if ! conda env list | grep -q "^${CONDA_ENV} "; then
        print_error "Conda 环境 '${CONDA_ENV}' 不存在"
        print_info "请先创建环境: conda create -n ${CONDA_ENV} python=3.12"
        exit 1
    fi
    
    print_success "Conda 环境检查通过"
}

# 检查环境变量文件
check_env_file() {
    print_info "检查环境变量配置..."
    
    if [ ! -f ".env" ]; then
        print_warning ".env 文件不存在,从模板复制..."
        cp env_template.txt .env
        print_warning "请编辑 .env 文件配置 API Key"
        exit 1
    fi
    
    print_success "环境变量文件存在"
}

# 停止服务
stop_services() {
    print_info "停止所有服务..."
    
    # 停止后端
    if [ -f "$PIDS_DIR/backend.pid" ]; then
        BACKEND_PID=$(cat "$PIDS_DIR/backend.pid")
        if ps -p $BACKEND_PID > /dev/null 2>&1; then
            kill $BACKEND_PID 2>/dev/null || true
            print_success "后端服务已停止 (PID: $BACKEND_PID)"
        fi
        rm -f "$PIDS_DIR/backend.pid"
    fi
    
    # 停止前端
    if [ -f "$PIDS_DIR/frontend.pid" ]; then
        FRONTEND_PID=$(cat "$PIDS_DIR/frontend.pid")
        if ps -p $FRONTEND_PID > /dev/null 2>&1; then
            kill $FRONTEND_PID 2>/dev/null || true
            print_success "前端服务已停止 (PID: $FRONTEND_PID)"
        fi
        rm -f "$PIDS_DIR/frontend.pid"
    fi
    
    # 清理端口
    print_info "清理端口占用..."
    lsof -ti:10002 | xargs kill -9 2>/dev/null || true
    lsof -ti:5173 | xargs kill -9 2>/dev/null || true
    
    print_success "服务停止完成"
}

# 启动后端服务
start_backend() {
    print_info "启动 LangGraph 后端服务..."
    
    cd "$SCRIPT_DIR/backend"
    
    # 设置 PYTHONPATH
    export PYTHONPATH="$SCRIPT_DIR/backend:$PYTHONPATH"
    
    # 加载环境变量
    set -a
    source "$SCRIPT_DIR/.env"
    set +a
    
    # 启动服务
    nohup conda run -n ${CONDA_ENV} --no-capture-output \
        uvicorn langgraph_agents.main_api:app \
        --host 0.0.0.0 \
        --port 10002 \
        --log-level info \
        > "$LOGS_DIR/langgraph_backend.log" 2>&1 &
    
    BACKEND_PID=$!
    echo $BACKEND_PID > "$PIDS_DIR/backend.pid"
    
    # 等待服务启动
    print_info "等待后端服务启动..."
    sleep 3
    
    # 检查服务是否启动成功
    if ps -p $BACKEND_PID > /dev/null 2>&1; then
        if curl -s http://localhost:10002/health > /dev/null 2>&1; then
            print_success "后端服务启动成功 (PID: $BACKEND_PID, Port: 10002)"
        else
            print_warning "后端服务启动中,请稍候..."
        fi
    else
        print_error "后端服务启动失败"
        cat "$LOGS_DIR/langgraph_backend.log"
        exit 1
    fi
    
    cd "$SCRIPT_DIR"
}

# 启动前端服务
start_frontend() {
    print_info "启动前端开发服务器..."
    
    cd "$SCRIPT_DIR/frontend"
    
    # 检查依赖
    if [ ! -d "node_modules" ]; then
        print_info "安装前端依赖..."
        npm install
    fi
    
    # 启动服务
    nohup npm run dev > "$LOGS_DIR/frontend.log" 2>&1 &
    
    FRONTEND_PID=$!
    echo $FRONTEND_PID > "$PIDS_DIR/frontend.pid"
    
    # 等待服务启动
    print_info "等待前端服务启动..."
    sleep 3
    
    if ps -p $FRONTEND_PID > /dev/null 2>&1; then
        print_success "前端服务启动成功 (PID: $FRONTEND_PID, Port: 5173)"
    else
        print_error "前端服务启动失败"
        cat "$LOGS_DIR/frontend.log"
        exit 1
    fi
    
    cd "$SCRIPT_DIR"
}

# 显示服务状态
show_status() {
    echo ""
    echo -e "${GREEN}========================================${NC}"
    echo -e "${GREEN}  📊 服务状态${NC}"
    echo -e "${GREEN}========================================${NC}"
    echo ""
    
    # 后端状态
    if [ -f "$PIDS_DIR/backend.pid" ]; then
        BACKEND_PID=$(cat "$PIDS_DIR/backend.pid")
        if ps -p $BACKEND_PID > /dev/null 2>&1; then
            echo -e "${GREEN}✓${NC} 后端服务: ${GREEN}运行中${NC} (PID: $BACKEND_PID)"
            echo -e "  - LangGraph API: http://localhost:10002"
            echo -e "  - 健康检查: http://localhost:10002/health"
            echo -e "  - 模板列表: http://localhost:10002/templates"
        else
            echo -e "${RED}✗${NC} 后端服务: ${RED}已停止${NC}"
        fi
    else
        echo -e "${YELLOW}?${NC} 后端服务: ${YELLOW}未启动${NC}"
    fi
    
    echo ""
    
    # 前端状态
    if [ -f "$PIDS_DIR/frontend.pid" ]; then
        FRONTEND_PID=$(cat "$PIDS_DIR/frontend.pid")
        if ps -p $FRONTEND_PID > /dev/null 2>&1; then
            echo -e "${GREEN}✓${NC} 前端服务: ${GREEN}运行中${NC} (PID: $FRONTEND_PID)"
            echo -e "  - 开发服务器: http://localhost:5173"
        else
            echo -e "${RED}✗${NC} 前端服务: ${RED}已停止${NC}"
        fi
    else
        echo -e "${YELLOW}?${NC} 前端服务: ${YELLOW}未启动${NC}"
    fi
    
    echo ""
    echo -e "${BLUE}日志位置:${NC}"
    echo -e "  - 后端: $LOGS_DIR/langgraph_backend.log"
    echo -e "  - 前端: $LOGS_DIR/frontend.log"
    echo ""
}

# 查看日志
tail_logs() {
    print_info "实时查看日志 (Ctrl+C 退出)..."
    tail -f "$LOGS_DIR/langgraph_backend.log" "$LOGS_DIR/frontend.log"
}

# 清理函数
cleanup() {
    echo ""
    print_info "正在清理..."
    stop_services
    exit 0
}

# 捕获信号
trap cleanup SIGINT SIGTERM

# 主函数
main() {
    print_banner
    
    # 解析命令行参数
    case "${1:-start}" in
        start)
            check_conda_env
            check_env_file
            stop_services
            start_backend
            start_frontend
            show_status
            ;;
        stop)
            stop_services
            ;;
        restart)
            stop_services
            sleep 2
            check_conda_env
            check_env_file
            start_backend
            start_frontend
            show_status
            ;;
        status)
            show_status
            ;;
        logs)
            tail_logs
            ;;
        *)
            echo "用法: $0 {start|stop|restart|status|logs}"
            echo ""
            echo "命令说明:"
            echo "  start   - 启动所有服务"
            echo "  stop    - 停止所有服务"
            echo "  restart - 重启所有服务"
            echo "  status  - 查看服务状态"
            echo "  logs    - 实时查看日志"
            exit 1
            ;;
    esac
}

# 执行主函数
main "$@"
