FROM python:3.11-slim

# Install system dependencies (FFmpeg + PostgreSQL client libs)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libpq-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps before copying source (layer cache optimization)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Create runtime data directories
RUN mkdir -p /app/uploads /app/frames /app/faiss_index

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
