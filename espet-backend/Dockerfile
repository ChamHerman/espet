FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Kuala_Lumpur \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive \
    OMP_NUM_THREADS=2 \
    CT2_NUM_THREADS=2 \
    HF_HOME=/root/.cache/huggingface \
    FASTEMBED_CACHE_PATH=/root/.cache/fastembed

WORKDIR /app

# System dependencies for voice pipeline (ffmpeg, PyAV), MediaPipe/OpenCV (libgl1/libgles2/libegl1/libglib2.0-0) & healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ffmpeg \
    curl \
    libgl1 \
    libglib2.0-0 \
    libgles2 \
    libegl1 \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (cached across code-only commits)
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Copy backend source & pre-built static dashboard
COPY . .

# Ensure persistent mount points exist
RUN mkdir -p /app/data /app/db /app/static /root/.cache/huggingface /root/.cache/fastembed /root/.insightface

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
