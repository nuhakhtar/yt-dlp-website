#!/usr/bin/env bash
set -e

echo "==> Install Python dependencies"
pip install -r requirements.txt

# Install Node.js for yt-dlp n-challenge solving
if ! command -v node >/dev/null 2>&1; then
  echo "==> Downloading Node.js LTS (linux x64)"
  curl -fsSL -o /tmp/node.tar.xz https://nodejs.org/dist/v20.18.0/node-v20.18.0-linux-x64.tar.xz
  tar -xJf /tmp/node.tar.xz -C /tmp
  cp -r /tmp/node-v20.18.0-linux-x64/bin/* /usr/local/bin/
  cp -r /tmp/node-v20.18.0-linux-x64/lib/* /usr/local/lib/ 2>/dev/null || true
  rm -rf /tmp/node-v20.18.0-linux-x64 /tmp/node.tar.xz
  echo "==> Node.js installed"
else
  echo "==> Node.js already available"
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "==> Downloading static ffmpeg (amd64)"
  mkdir -p .bin
  curl -fsSL -o /tmp/ffmpeg.tar.xz https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz
  tar -xJf /tmp/ffmpeg.tar.xz -C /tmp
  FF_DIR=$(ls -d /tmp/ffmpeg-*-amd64-static | head -n 1)
  cp "$FF_DIR/ffmpeg" .bin/ffmpeg
  cp "$FF_DIR/ffprobe" .bin/ffprobe
  chmod +x .bin/ffmpeg .bin/ffprobe
  rm -rf "$FF_DIR" /tmp/ffmpeg.tar.xz
  echo "==> ffmpeg installed to .bin/"
else
  echo "==> ffmpeg already available"
fi

echo "==> Build selesai"
