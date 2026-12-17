#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p build/tmp build/modules
export TMPDIR="$PWD/build/tmp" CLANG_MODULE_CACHE_PATH="$PWD/build/modules"
xcrun --sdk macosx clang -fobjc-arc -fmodules -fmodules-cache-path="$CLANG_MODULE_CACHE_PATH" \
    -mmacosx-version-min=14.0 -Wall -Wextra -Werror -O2 vision.m \
    -framework Foundation -framework Vision -framework CoreML -framework CoreImage \
    -framework ImageIO -framework CoreGraphics -framework Metal -o build/vision
