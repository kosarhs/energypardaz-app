FROM python:3.11-slim

WORKDIR /app

# System deps needed to build psycopg2-binary / other wheels
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq-dev gcc libreoffice-calc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# `--reload-dir app` (not the default: everything under the working
# directory) - uploaded campaign banners land in `/app/uploads`, and
# without this, every image upload would trigger a full server reload.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "app"]
