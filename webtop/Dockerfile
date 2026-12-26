FROM lscr.io/linuxserver/webtop:debian-xfce
USER root
RUN apt-get update && apt-get install -y --no-install-recommends chromium socat && rm -rf /var/lib/apt/lists/*
COPY start-cctv-browser /usr/local/bin/start-cctv-browser
RUN chmod +x /usr/local/bin/start-cctv-browser
