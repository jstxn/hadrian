# The planner and the page in one container, for any machine with Docker, a Mac included:
#   docker compose up --build    then open http://localhost:8000/
# The first stage builds the page; the second runs the planner, which serves the built page beside its /api.
# Python 3.11 and Node 22 are the oldest the README asks for, so the image builds on what it promises.

FROM node:22-slim AS page
WORKDIR /app/crate-designer
COPY crate-designer/package.json crate-designer/package-lock.json ./
RUN npm ci
COPY docs/schema /app/docs/schema
COPY crate-designer ./
RUN npm run build

FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/
ENV UV_PYTHON_DOWNLOADS=never PATH=/app/pipeline/.venv/bin:$PATH
WORKDIR /app/pipeline
COPY pipeline/pyproject.toml pipeline/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
COPY pipeline ./
COPY --from=page /app/crate-designer/dist /app/crate-designer/dist
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
