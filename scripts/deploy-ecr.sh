#!/bin/bash
# Deploy to AWS ECR and ECS (recommended for this bundle size)

set -e

AWS_ACCOUNT=${AWS_ACCOUNT_ID:-"YOUR_ACCOUNT_ID"}
AWS_REGION=${AWS_REGION:-"us-east-1"}
ECR_REPO="recoverai"

echo "🔐 Logging into AWS ECR..."
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com

echo "📦 Building Docker image..."
docker build -t $ECR_REPO:latest .

echo "🏷️  Tagging image..."
docker tag $ECR_REPO:latest $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:latest

echo "📤 Creating ECR repository (if not exists)..."
aws ecr create-repository --repository-name $ECR_REPO --region $AWS_REGION 2>/dev/null || true

echo "🚀 Pushing to ECR..."
docker push $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:latest

echo ""
echo "✅ Image pushed! Deploy with:"
echo "   - AWS ECS: aws ecs create-service --cluster recoverai-cluster --service-name recoverai-api --task-definition recoverai-api:1"
echo "   - AWS AppRunner: aws apprunner create-service --source-configuration ImageRepository={ImageIdentifier=$AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:latest}"
