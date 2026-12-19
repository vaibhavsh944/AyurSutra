FROM python:3.12-slim

WORKDIR /workspace

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies (including CPU-only PyTorch & numpy for offline serving)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir numpy torch --index-url https://download.pytorch.org/whl/cpu

# Copy ai_service source
COPY . /workspace/ai_service

ENV PYTHONPATH=/workspace
ENV AI_ARTIFACTS_ROOT=/workspace/ai_service/artifacts
ENV PORT=8100
ENV TZ=Asia/Kolkata

EXPOSE 8100

CMD ["sh", "-c", "uvicorn ai_service.app.main:app --host 0.0.0.0 --port ${PORT:-8100}"]
