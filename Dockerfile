FROM python:3.12.3-slim

ARG SOURCE_COMMIT=unknown
ARG SOURCE_DIRTY=unknown
ENV SOURCE_COMMIT=$SOURCE_COMMIT
ENV SOURCE_DIRTY=$SOURCE_DIRTY

WORKDIR /app

RUN pip install --no-cache-dir uv==0.12.17

ENV UV_PROJECT_ENVIRONMENT=/app/.venv
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV HF_HOME=/cache/huggingface
ENV TOKENIZERS_PARALLELISM=false
ENV UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY src ./src
COPY data ./data
COPY configs ./configs
COPY prompts ./prompts
COPY evaluation ./evaluation
COPY scripts ./scripts
COPY tests ./tests
COPY tools ./tools

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

EXPOSE 8000 8001

CMD ["uvicorn", "hw3.agent.main:app", "--host", "0.0.0.0", "--port", "8000"]