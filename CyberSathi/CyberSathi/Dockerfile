FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m cyber
COPY src src
COPY web web
RUN mkdir /data && chown cyber /data
USER cyber
ENV CYBERSATHI_DB=/data/local.db
EXPOSE 8000
CMD ["uvicorn","src.main:app","--host","0.0.0.0","--port","8000"]
