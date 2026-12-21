# syntax=docker/dockerfile:1

# ---------------------------------------------------------------
# 小小词典 · 本地版 Docker 镜像
#
# 构建（默认含 Kokoro 神经发音模型，约 600MB）：
#   docker build -t kid-dict .
#
# 轻量版（不含神经发音模型，约 180MB，发音退回浏览器系统语音）：
#   docker build --build-arg WITH_TTS=0 -t kid-dict:slim .
# ---------------------------------------------------------------

ARG WITH_TTS=1

# ---------- 阶段 1：下载词典并建库 ----------
FROM python:3.12-slim AS builder

WORKDIR /app

# 这些依赖用于建库阶段自动生成英美双音标
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

COPY build_db.py .
RUN mkdir -p data \
    && python -c "import urllib.request; urllib.request.urlretrieve('https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv', 'data/ecdict.csv')" \
    && python build_db.py \
    && rm -f data/ecdict.csv \
    && python -c "import sqlite3; c=sqlite3.connect('data/ecdict.db'); n=c.execute('select count(*) from entries').fetchone()[0]; print('entries:', n); assert n > 700000"

# ---------- 阶段 2：运行时镜像 ----------
FROM python:3.12-slim

ARG WITH_TTS=1

ENV PYTHONUNBUFFERED=1 \
    KIDDICT_TTS=on

WORKDIR /app

# onnxruntime 在 Linux 上需要 libgomp
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# 运行时依赖（包含发音依赖；WITH_TTS=0 时依然保留代码路径，只是没有模型文件）
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

# 复制程序文件与预建数据库
COPY . .
COPY --from=builder /app/data/ecdict.db /app/data/ecdict.db

# 可选下载 Kokoro 模型权重（Apache-2.0）
RUN mkdir -p data/models data/tts-cache \
    && if [ "$WITH_TTS" = "1" ]; then \
         BASE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"; \
         python -c "import urllib.request; urllib.request.urlretrieve('$BASE/kokoro-v1.0.onnx', 'data/models/kokoro-v1.0.onnx')"; \
         python -c "import urllib.request; urllib.request.urlretrieve('$BASE/voices-v1.0.bin', 'data/models/voices-v1.0.bin')"; \
       fi

# 非 root 运行
RUN useradd -m -u 1000 kiddict \
    && chown -R kiddict:kiddict /app
USER kiddict

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/random', timeout=3)" || exit 1

CMD ["python3", "app.py", "--host", "0.0.0.0", "--port", "8765", "--no-browser"]
