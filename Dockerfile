FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory /workspace \
    && useradd -m app

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

USER app
ENV REPO_AGENT_HOME=/home/app/.repo_agent
WORKDIR /workspace
EXPOSE 8765

ENTRYPOINT ["repo-agent"]
CMD ["serve", "--path", "/workspace", "--host", "0.0.0.0", "--port", "8765"]
