# Deployment Guide for RecoverAI

## Bundle Size Issue (505 MB → 500 MB limit)

Your application exceeds the AWS Lambda 500 MB size limit. Here's how to fix it:

### ✅ Solution: Use Lambda Layers

**Step 1: Create a Lambda Layer for Dependencies**

```bash
# Install dependencies in isolated directory
mkdir -p lambda_layer/python
pip install -r requirements.txt -t lambda_layer/python \
  --platform manylinux2014_x86_64 \
  --implementation cp \
  --python 3.11 \
  --only-binary=:all: \
  --no-cache-dir

# Create ZIP for Lambda Layer
zip -r recoverai-dependencies.zip lambda_layer/
```

**Step 2: Deploy Layer to AWS Lambda**

```bash
aws lambda publish-layer-version \
  --layer-name recoverai-deps \
  --zip-file fileb://recoverai-dependencies.zip \
  --compatible-runtimes python3.11 \
  --region us-east-1
```

**Step 3: Deploy Function Code**

```bash
# Build only code package
zip -r recoverai-function.zip src/ main.py deployment.py \
  --exclude "tests/*" "__pycache__/*" "*.pyc"

aws lambda create-function \
  --function-name recoverai-api \
  --runtime python3.11 \
  --role arn:aws:iam::YOUR_ACCOUNT:role/lambda-role \
  --handler deployment.lambda_handler \
  --zip-file fileb://recoverai-function.zip \
  --layers arn:aws:lambda:us-east-1:ACCOUNT:layer:recoverai-deps:1 \
  --environment Variables="{AUDIT_DB_PATH=/tmp/audit.db,MODEL_PATH=/tmp/models/risk_model.joblib}" \
  --timeout 60 \
  --memory-size 512
```

### 📊 Size Breakdown

| Component | Size |
|-----------|------|
| Dependencies (Layer) | ~400 MB |
| Source Code | ~5 MB |
| **Total** | **~405 MB** ✅ |

### 🚀 Alternative Deployment Options

**Option 1: Docker Container (AWS ECR)**
```bash
docker build -t recoverai .
aws ecr create-repository --repository-name recoverai
docker tag recoverai:latest ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/recoverai:latest
docker push ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/recoverai:latest
```

**Option 2: Google Cloud Run**
```bash
gcloud run deploy recoverai \
  --source . \
  --platform managed \
  --region us-central1 \
  --memory 512Mi
```

**Option 3: Heroku**
```bash
heroku create recoverai-api
git push heroku main
```

### 📝 Files Created

- `requirements-prod.txt` - Minimal dependencies
- `requirements-dev.txt` - All dependencies for local development
- `deployment.py` - Lambda handler and cloud function adapters
- `pyproject.toml` - Modular dependency management
- `scripts/build-serverless.sh` - Automated build script

### ⚙️ Configuration

Set environment variables:
```bash
RECOVERAI_API_KEY=your-secret-key
AUDIT_DB_PATH=/tmp/audit.db  # Use /tmp for Lambda
MODEL_PATH=/tmp/models/risk_model.joblib
```

---

**Need help?** Run the build script:
```bash
chmod +x scripts/build-serverless.sh
./scripts/build-serverless.sh
```
