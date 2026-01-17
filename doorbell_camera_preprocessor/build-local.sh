#!/bin/bash
set -euo pipefail

# Location of your add-on folder (adjust if needed)
ADDON_DIR="$(dirname "$0")"

cd "$ADDON_DIR"

echo "🔍 Reading version from config.yaml..."
VERSION=$(yq '.version' config.yaml)
echo "   → version: $VERSION"

echo "🔄 Syncing BUILD_VERSION in config.yaml..."
yq -i ".build.args.BUILD_VERSION = \"$VERSION\"" config.yaml
echo "   → BUILD_VERSION updated"

echo "🐳 Building Docker image..."
docker build \
  --build-arg BUILD_VERSION="$VERSION" \
  -t local_doorbell_preprocessor:"$VERSION" \
  .

echo "✅ Build complete: local_doorbell_preprocessor:$VERSION"
