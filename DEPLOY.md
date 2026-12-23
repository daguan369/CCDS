# CCDS 部署指南

## 环境要求

- Python 3.10+
- Windows / Linux / macOS
- 4GB+ RAM (推荐 8GB)
- 可选: NVIDIA GPU + CUDA 11.x+ (用于GPU加速)

## 安装

```bash
# 1. 克隆/解压项目
cd 芯片自动研发系统

# 2. 安装依赖
pip install numpy scipy fastapi uvicorn

# 3. 可选: GPU加速
pip install cupy-cuda12x

# 4. 验证
python validate.py
```

## 启动服务

```bash
# 开发模式
python server.py

# 生产模式 (Linux)
uvicorn server:app --host 0.0.0.0 --port 8892 --workers 4

# 访问
http://localhost:8892/ui
```

## Docker 部署

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install numpy scipy fastapi uvicorn
EXPOSE 8892
CMD ["python", "server.py"]
```

```bash
docker build -t ccds .
docker run -p 8892:8892 ccds
```

## GPU 集群部署

```bash
# 单GPU
pip install cupy-cuda12x
python -c "from edf_scalable_solver import ScalableSolver; print('GPU ready')"

# 多GPU (通过环境变量)
CUDA_VISIBLE_DEVICES=0,1,2,3 python server.py
```

## 端口配置

默认端口 8892，修改 server.py:
```python
uvicorn.run(app, host="0.0.0.0", port=8892)
```

## 健康检查

```bash
curl http://localhost:8892/api/health
# {"status":"ok","j":1.6065,"y0":10.0,"designs":0}
```

## 常见问题

| 问题 | 解决 |
|------|------|
| SciPy not found | `pip install scipy` |
| 端口占用 | 修改 server.py 端口号 |
| CuPy not found | GPU不需要也可运行，CPU自动fallback |
| 内存不足 | 减小 SolverConfig.grid_size |

## 文件权限

```bash
# Linux
chmod +x server.py validate.py
mkdir -p outputs
chmod 755 outputs
```
