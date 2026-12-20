FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd -g 10001 majuri \
    && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin majuri \
    && mkdir -p /app/data/media && chown -R majuri:majuri /app/data
COPY app ./app
COPY migrations ./migrations
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
