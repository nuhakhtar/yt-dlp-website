#!/usr/bin/env bash
set -e

echo "==> Install Python dependencies"
pip install -r requirements.txt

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
