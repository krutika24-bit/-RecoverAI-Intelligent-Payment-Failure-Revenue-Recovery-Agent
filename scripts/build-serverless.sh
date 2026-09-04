#!/bin/bash
# Build script for serverless deployment with bundle size optimization

set -e

echo "🔨 Building RecoverAI for serverless deployment..."

# Clean previous builds
rm -rf dist/ build/ *.egg-info __pycache__ .pytest_cache

# 1. Create Lambda layer for heavy dependencies
echo "📦 Building ML dependencies layer..."
mkdir -p lambda_layer/python
pip install -r requirements.txt -t lambda_layer/python --platform manylinux2014_x86_64 --implementation cp --python 3.11 --only-binary=:all: --no-cache-dir

# 2. Verify bundle size
LAYER_SIZE=$(du -sh lambda_layer | cut -f1)
echo "✅ Lambda layer size: $LAYER_SIZE"

# 3. Create deployment package
echo "📦 Creating deployment package..."
zip -r recoverai-layer.zip lambda_layer -q

# 4. Copy only source files
mkdir -p deploy/src
cp -r src/ deploy/
cp main.py deploy/
cp requirements-prod.txt deploy/requirements.txt
cp deployment.py deploy/
cp .env.example deploy/

# 5. Package for deployment
cd deploy
zip -r ../recoverai-function.zip . -q --exclude "tests/*" "docs/*" "*.pyc" "__pycache__/*"
cd ..

# 6. Verify final size
FUNC_SIZE=$(du -sh recoverai-function.zip | cut -f1)
echo "✅ Function package size: $FUNC_SIZE"

echo ""
echo "🎉 Build complete!"
echo "   - Lambda layer: recoverai-layer.zip"
echo "   - Function code: recoverai-function.zip"
