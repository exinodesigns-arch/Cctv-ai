FROM python:3.11-slim-bookworm
ENV PYTHONUNBUFFERED=1 DISPLAY=:99 HOME=/home/lab PLAYWRIGHT_BROWSERS_PATH=/opt/pw
RUN apt-get update && apt-get install -y --no-install-recommends xvfb x11vnc openbox novnc websockify xauth ffmpeg libgl1 libglib2.0-0 ca-certificates fonts-liberation && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/lab
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium && chmod -R a+rX /opt/pw
RUN useradd -m -u 1000 lab && mkdir -p /data && chown lab:lab /data
COPY app app
COPY web web
COPY scripts/entry.sh /usr/local/bin/entry
RUN chmod +x /usr/local/bin/entry
USER lab
EXPOSE 8000 6080
ENTRYPOINT ["/usr/local/bin/entry"]
