# Photosight API Dockerfile
# Privacy-first computer vision service

FROM ubuntu:22.04

# Set working directory
WORKDIR /app

# Install Python and system dependencies
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
    software-properties-common \
    && add-apt-repository ppa:deadsnakes/ppa -y \
    && apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
    python3.11 \
    python3.11-distutils \
    python3-pip \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN python3.11 -m pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY photosight/ ./photosight/
COPY config.yaml ./config.yaml

# Create non-root user for security
RUN useradd -m -u 1000 photosight && \
    chown -R photosight:photosight /app
USER photosight

# Set privacy-first environment defaults
ENV ENABLE_TELEMETRY=false
ENV STORE_TEMP_FILES=false
ENV MAX_IMAGE_SIZE_MB=10
ENV PYTHONPATH=/app

# Health check endpoint (avoid external deps)
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD python3.11 -c "import sys, urllib.request; \
    try: \
        r = urllib.request.urlopen('http://localhost:8000/health', timeout=10); \
        sys.exit(0 if r.status == 200 else 1) \
    except: sys.exit(1)"

# Expose port
EXPOSE 8000

# Start the application with Gunicorn + Eventlet for SocketIO
ENV SOCKETIO_ASYNC_MODE=eventlet
CMD ["gunicorn", "--worker-class", "eventlet", "-w", "1", "-b", "0.0.0.0:8000", "photosight.api.wsgi:app"]
