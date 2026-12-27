FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 TWIGGY_DB=/data/twiggy.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home twiggy && mkdir -p /data && chown twiggy:twiggy /data
COPY twiggy ./twiggy
COPY --from=frontend /build/dist ./frontend/dist
COPY data ./data
COPY run.py .
USER twiggy
EXPOSE 8000
VOLUME ["/data"]
CMD ["python", "run.py"]
