FROM python:3.12-slim
WORKDIR /app
COPY src src
COPY records records
ENV PYTHONPATH=/app/src
ENTRYPOINT ["python", "-m", "regagent.ask", "--server", "http://model:11434"]
