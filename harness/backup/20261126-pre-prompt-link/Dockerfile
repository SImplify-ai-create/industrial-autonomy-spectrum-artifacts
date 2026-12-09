# Harness 比赛镜像（linux/amd64，离线运行）
# 构建：scripts/build_image.ps1
# 入口：python /app/harness.py {describe|train|predict}
FROM --platform=linux/amd64 python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HARNESS_ROOT=/app \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2

WORKDIR /app

COPY requirements.docker.txt /app/requirements.docker.txt
RUN pip install --no-cache-dir -r /app/requirements.docker.txt

COPY harness.py contest_submission.py /app/
COPY baselines /app/baselines
COPY harness /app/harness
COPY config /app/config
COPY knowledge_base /app/knowledge_base

RUN find /app -name "__pycache__" -type d -prune -exec rm -rf {} + \
    && find /app -name "*.pyc" -delete

ENTRYPOINT ["python", "/app/harness.py"]
CMD ["describe"]
