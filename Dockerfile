# Hosted API image (used by render.yaml). Build from the repository root:  docker build -t veriglyph-api .
# The demo data is fictional and generated here, so no data files need to be committed (AGENTS.md rule 6).
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend backend
COPY scripts scripts
COPY data/rules data/rules
COPY data/eval/recall_patterns.json data/eval/recall_patterns.json

# A small fictional set (about 5,000 labels) keeps the free 1 GB database comfortable.
RUN python -I scripts/data/generate_large.py . --families 40 --seed 777 --events 400 \
        --recalls data/eval/recall_patterns.json \
    && rm -rf data/eval/impact_truth_large.json data/eval/ground_truth_large.json

COPY docs docs
RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
CMD ["sh", "scripts/deploy/start.sh"]
