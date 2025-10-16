FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Expose ports
EXPOSE 3000
EXPOSE 42000-42500/udp

# Run the application
CMD ["python", "-m", "app.main"]
