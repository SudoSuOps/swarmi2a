# SwarmI2A Gateway Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY app/ ./app/

# Create directories for data
RUN mkdir -p /var/lib/swarmi2a /var/log/swarmi2a

# Environment defaults
ENV HOST=0.0.0.0
ENV PORT=8420
ENV LOG_LEVEL=INFO

# Expose port
EXPOSE 8420

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8420/health || exit 1

# Run
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8420"]
