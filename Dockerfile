# ── Base ───────────────────────────────────────────────────────────────────────
FROM python:3.12-slim

# ── System deps ────────────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ── Working dir ────────────────────────────────────────────────────────────────
WORKDIR /app

# ── Python deps (cached layer) ─────────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Source ─────────────────────────────────────────────────────────────────────
COPY bot.py .

# ── Non-root user ──────────────────────────────────────────────────────────────
RUN useradd -m botuser
USER botuser

# ── Start ──────────────────────────────────────────────────────────────────────
CMD ["python", "bot.py"]
