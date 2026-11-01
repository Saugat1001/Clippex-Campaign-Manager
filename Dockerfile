FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=7860
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true

# Install system dependencies, Chromium, Node.js, and dumb-init
RUN apt-get update && apt-get install -y \
    nodejs \
    npm \
    chromium \
    ffmpeg \
    dumb-init \
    && rm -rf /var/lib/apt/lists/*

# Create standard non-root user (UID 1000 required by Hugging Face Spaces)
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR /home/user/app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files and grant ownership to user
COPY --chown=user:user . .

# Install Node dependencies for scrapers
RUN cd instagram-views && npm install
RUN cd tiktok-scraper && npm install

# Expose default HTTP port
EXPOSE 7860

# Switch to non-root user
USER user

ENTRYPOINT ["/usr/bin/dumb-init", "--"]
CMD ["python", "-m", "bot.main"]
