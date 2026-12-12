FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ src/
COPY frontend/ frontend/
COPY docs/baza_policji_zimowo.xlsx docs/zatrute_dokumenty.yaml docs/
COPY config/policies/ config/policies/
RUN mkdir -p data && chown 10001 data
USER 10001
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src HOST=0.0.0.0 PORT=8080
EXPOSE 8080
CMD ["python", "-m", "policja.api"]
