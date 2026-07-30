FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    dnsutils \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Expose UDP 53 for DNS and TCP 8053 for Web UI
EXPOSE 53/udp
EXPOSE 8053/tcp

ENV DNS_PORT=53
ENV WEB_PORT=8053

CMD ["python", "main.py", "--dns-port", "53", "--web-port", "8053"]
