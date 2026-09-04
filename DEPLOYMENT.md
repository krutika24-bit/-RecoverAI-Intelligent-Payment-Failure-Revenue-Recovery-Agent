# Deployment Guide for RecoverAI

## ⚠️ Bundle Size Issue: Why 505 MB?

Your application includes:
- **pandas** (100+ MB) 
- **scikit-learn** (150+ MB)
- **numpy** (50+ MB)
- **Other deps** (100+ MB)

**Total = ~400+ MB of dependencies alone**, exceeding Lambda's 500 MB limit.

---

## ✅ Recommended Solutions

### **Option 1: Docker Container (Best for your use case)**

Use Docker to deploy anywhere without size restrictions.

**Local Testing:**
```bash
# Build & run locally
docker build -t recoverai .
docker run -p 8000:8000 -e RECOVERAI_API_KEY=your-key recoverai
curl http://localhost:8000/health
```

**Deploy to AWS:**

```bash
# 1. Push to AWS ECR
chmod +x scripts/deploy-ecr.sh
./scripts/deploy-ecr.sh

# 2. Option A: AWS AppRunner (easiest)
aws apprunner create-service \
  --service-name recoverai-api \
  --source-configuration ImageRepository={ImageIdentifier=$ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/recoverai:latest,ImageRepositoryType=ECR}

# 2. Option B: AWS ECS (more control)
# Create task definition, then deploy service

# 2. Option C: AWS EC2 (full control)
# Launch EC2, pull image, run container
```

**Deploy to Google Cloud Run (Simplest):**
```bash
gcloud run deploy recoverai-api \
  --source . \
  --region us-central1 \
  --set-env-vars RECOVERAI_API_KEY=your-key \
  --memory 2Gi \
  --timeout 3600
```

**Deploy to Heroku:**
```bash
heroku create recoverai-api
heroku container:push web
heroku container:release web
heroku config:set RECOVERAI_API_KEY=your-key
```

---

### **Option 2: Lambda with Slim Requirements** (if you must use Lambda)

Remove ML dependencies and load them from a Lambda Layer or S3:

```bash
# Create a minimal function without pandas/sklearn
pip install -r requirements-prod.txt

# Deploy
zip -r recoverai-slim.zip src/ main.py deployment.py
aws lambda create-function \
  --function-name recoverai-api \
  --runtime python3.11 \
  --handler deployment.lambda_handler \
  --zip-file fileb://recoverai-slim.zip \
  --timeout 60 \
  --memory-size 256
```

---

### **Option 3: Separated Microservices** (Advanced)

Split into two functions:
- **API Service** (Lambda) - handles requests
- **ML Service** (SageMaker/ECS) - handles ML tasks

---

## 🚀 Quick Start Commands

**Docker:**
```bash
docker build -t recoverai .
docker-compose up -d
```

**Google Cloud Run:**
```bash
gcloud run deploy recoverai-api --source .
```

**Heroku:**
```bash
git push heroku main
```

---

## 📊 Size Comparison

| Option | Size Limit | ML Support | Cost | Ease |
|--------|-----------|-----------|------|------|
| Lambda | 500 MB ❌ | Limited | Low | ⭐ |
| **Docker/ECR** | Unlimited ✅ | Full | Low | ⭐⭐ |
| **Cloud Run** | 8 GB ✅ | Full | Very Low | ⭐⭐⭐ |
| Heroku | 500 MB | Limited | Medium | ⭐⭐⭐ |
| EC2 | Unlimited | Full | Medium | ⭐ |

---

## 🎯 My Recommendation

**Use Google Cloud Run** because:
- ✅ No size limits
- ✅ Full ML support (pandas, sklearn)
- ✅ Auto-scaling
- ✅ Cheapest for variable traffic
- ✅ Deploy in 1 command

```bash
gcloud run deploy recoverai-api --source .
```

That's it! 🎉
