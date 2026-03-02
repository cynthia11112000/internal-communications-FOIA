FROM python:3.11-slim

# Install system dependencies (Tesseract + Dutch language pack + poppler)
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    tesseract-ocr-nld \
    poppler-utils \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
