# Learned search backend for AWS Lambda (arm64). Build from the repository root:
#   docker build --platform linux/arm64 -f deploy/lambda/Dockerfile .
# The model files are NOT in git. The deploy workflow downloads them from S3 into
# data/lambda-model/ (ignored by .gitignore) before building:
#   data/lambda-model/serving_cross_encoder_v6/   manifest.json, catalog.json, retrieval.npz, cross_encoder.pt
#   data/lambda-model/minilm-local/               base MiniLM encoder and tokenizer
# Python 3.12: numpy 2.5 (the tested version) no longer supports 3.11.
FROM public.ecr.aws/lambda/python:3.12

# Lambda's file system is read-only except /tmp; the models are loaded offline.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HOME=/tmp/hf \
    TOKENIZERS_PARALLELISM=false \
    MODEL_DIR=/opt/model \
    TORCH_THREADS=2

COPY deploy/lambda/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r /tmp/requirements.txt

COPY modules/1_search/learned_search ${LAMBDA_TASK_ROOT}/learned_search
COPY modules/1_search/serve_learned_search.py deploy/lambda/handler.py ${LAMBDA_TASK_ROOT}/
COPY data/lambda-model/ /opt/model/

CMD ["handler.handler"]
