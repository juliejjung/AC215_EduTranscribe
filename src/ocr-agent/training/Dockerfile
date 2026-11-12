FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir scikit-learn==1.6.1 google-cloud-storage==3.17.1 wandb==0.31.0
COPY train_review_priority.py .
ENTRYPOINT ["python", "-B", "/app/train_review_priority.py"]
