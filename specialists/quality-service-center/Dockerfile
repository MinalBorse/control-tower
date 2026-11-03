# Werk Nord Quality and Service Excellence Center: one container that runs the dashboard.
# WHY Docker? The app then runs the same way on every computer and server ("works on my machine" is gone).
FROM python:3.12-slim

# uv installs the exact package versions from uv.lock, fast.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --frozen || uv sync --no-dev

COPY . .
EXPOSE 8501
# Demo mode unless OPENROUTER_API_KEY is passed in with: docker run -e OPENROUTER_API_KEY=... (never bake keys into the image)
CMD ["uv", "run", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
