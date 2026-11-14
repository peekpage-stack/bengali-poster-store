# Base image with Python 3.11 optimized for size
FROM python:3.11-slim

# Set the working directory inside the container
WORKDIR /app

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system-level dependencies for psycopg2 (Postgres) and Pillow (Images)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy the requirements file and install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

# Copy the rest of the application code into the container
COPY . .

# Collect static files for Django admin interface (ignores if none exist)
RUN python manage.py collectstatic --noinput || true

# Expose port 8000 for the Gunicorn server
EXPOSE 8000

# Start the Gunicorn WSGI server, binding to all interfaces (0.0.0.0)
CMD exec gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 0 config.wsgi:application