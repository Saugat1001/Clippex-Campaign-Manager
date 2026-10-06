FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install Node.js, npm, and Chromium for the Instagram scraper
RUN apt-get update && apt-get install -y \
    nodejs \
    npm \
    chromium \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Tell puppeteer to use the installed Chromium
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Install node dependencies for the modules
RUN cd instagram-views && npm install
RUN cd tiktok-scraper && npm install

RUN apt-get update && apt-get install -y dumb-init

ENTRYPOINT ["/usr/bin/dumb-init", "--"]
CMD ["python", "-m", "bot.main"]
