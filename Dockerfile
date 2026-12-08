FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Seoul
COPY exhibition/requirements.txt exhibition/requirements.txt
RUN python -m pip install --no-cache-dir -r exhibition/requirements.txt
COPY . .
RUN mkdir -p outputs/exhibition_runs && chown 1000:1000 outputs/exhibition_runs
USER 1000:1000
EXPOSE 8766
CMD ["python", "-m", "exhibition.server", "--bind", "0.0.0.0", "--port", "8766"]
