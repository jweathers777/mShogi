ARG PYTHON_BASE=python:3.13.15-slim@sha256:7c61056e61ac89e852de05f3dc6fa51a6dd2181797bceed46aa725dd7cb2cd3b
FROM ${PYTHON_BASE}
WORKDIR /opt/mshogi
COPY tools/learning/pyproject.toml tools/learning/uv.lock tools/learning/
RUN pip install --no-cache-dir uv==0.12.18 \
    && uv sync --locked --no-dev --project tools/learning
COPY tools/learning/*.py tools/learning/
COPY tools/experiments/*.py tools/experiments/
ENV PATH="/opt/mshogi/tools/learning/.venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3"]
