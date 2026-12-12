FROM python:3.12-slim
WORKDIR /app
COPY deploy/placeholder.py .
USER 10001
ENV PYTHONUNBUFFERED=1
ENV PORT=8080
EXPOSE 8080
CMD ["python", "placeholder.py"]
