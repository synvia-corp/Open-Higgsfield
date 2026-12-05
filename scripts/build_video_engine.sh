#!/bin/sh
# Builds the program that makes videos on this computer (stable-diffusion.cpp) into ./engine.
# Needs git, cmake and a C++ compiler; on an NVIDIA card also the CUDA toolkit. Takes a while.
set -e
COMMIT=c7e2aaa007c7b1b8b36f38a32ec5e01fd461e50e   # the version this app was tested with
cd "$(dirname "$0")/.."

command -v cmake >/dev/null || { echo "Install cmake first (pip install cmake)."; exit 1; }
PATH="$PATH:/usr/local/cuda/bin"
if [ "$(uname)" = Darwin ]; then
  BACKEND=-DSD_METAL=ON
elif command -v nvcc >/dev/null; then
  BACKEND=-DSD_CUDA=ON
else
  echo "No CUDA compiler (nvcc) found. Install the NVIDIA CUDA toolkit first."; exit 1
fi

[ -d engine/.git ] || git clone https://github.com/leejet/stable-diffusion.cpp.git engine
git -C engine fetch -q origin "$COMMIT"
git -C engine checkout -q "$COMMIT"
git -C engine submodule update --init --recursive

cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release $BACKEND
cmake --build engine/build --config Release --target sd-cli --parallel "${JOBS:-8}"

command -v ffmpeg >/dev/null || echo "Also install ffmpeg: it turns the result into an MP4."
echo "Done. Restart the app."
