FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml uv.lock Makefile README.md PLAN.md AGENTS.md ./
COPY src ./src
COPY config ./config
COPY scripts ./scripts
COPY tests ./tests

RUN pip install --no-cache-dir uv==0.7.21 \
    && uv sync --frozen --no-dev

CMD ["/app/.venv/bin/python", "-m", "src.main"]

