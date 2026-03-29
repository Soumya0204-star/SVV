# Base runtime image
FROM python:3-slim

# Keep runtime logs immediate and avoid creating .pyc files.
ENV PYTHONDONTWRITEBYTECODE=1 \
	PYTHONUNBUFFERED=1

# All app files live here.
WORKDIR /app

# Copy only dependency manifest first for better layer caching.
COPY requirements.txt /app/

# Install dependencies without keeping pip cache to reduce image size.
RUN python -m pip install --upgrade pip \
	&& python -m pip install --no-cache-dir -r requirements.txt

# Copy source code after dependencies so code changes do not reinstall packages.
COPY . /app

# Run as non-root user for better container security.
RUN adduser -u 5678 --disabled-password --gecos "" appuser \
	&& chown -R appuser /app
USER appuser

# Default command (overridden by debug compose/task when needed).
CMD ["python", "main.py"]
