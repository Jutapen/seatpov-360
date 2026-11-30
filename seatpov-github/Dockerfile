# Dockerfile multi-purpose: menjalankan pipeline HLS terenkripsi (ffmpeg + openssl) saat build
# bila media/out/master.m3u8 belum ada, lalu menjalankan FastAPI (API + 4 layar frontend).
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg openssl curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY frontend ./frontend
COPY media ./media
COPY pytest.ini README.md ./

# Bangun HLS terenkripsi AES-128 saat image dibuat (untuk Big Buck Bunny & Sintel).
# Jika sumber lokal ada, pakai itu; jika tidak, unduh trailer CC BY 3.0 dari Blender.
RUN cd media && \
    if [ ! -f out/master.m3u8 ]; then \
      if [ -f ingest/bbb/source_norm.mp4 ]; then \
        bash make_hls.sh ingest/bbb/source_norm.mp4 out; \
      else \
        mkdir -p src && \
        (curl -fL --retry 2 -o src/bbb_trailer_1080p.mov https://download.blender.org/peach/trailer/trailer_1080p.mov && \
         python3 ingest.py src/bbb_trailer_1080p.mov --id bbb --title "Big Buck Bunny" && \
         bash make_hls.sh ingest/bbb/source_norm.mp4 out && \
         rm -rf src/bbb_trailer_1080p.mov ingest/bbb/source_norm.mp4) || bash make_hls.sh; \
      fi; \
    fi && \
    if [ ! -f out/sintel/master.m3u8 ]; then \
      if [ -f ingest/sintel/source_norm.mp4 ]; then \
        bash make_hls.sh ingest/sintel/source_norm.mp4 out/sintel; \
      else \
        mkdir -p src && \
        (curl -fL --retry 2 -o src/sintel_trailer_720p.mp4 https://download.blender.org/durian/trailer/sintel_trailer-720p.mp4 && \
         python3 ingest.py src/sintel_trailer_720p.mp4 --id sintel --title "Sintel" --poster-at 30 && \
         bash make_hls.sh ingest/sintel/source_norm.mp4 out/sintel && \
         rm -rf src ingest/sintel/source_norm.mp4) || true; \
      fi; \
    fi

ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
