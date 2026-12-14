FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY server/Server/requirements.txt /app/server/Server/requirements.txt
RUN pip install --no-cache-dir -r server/Server/requirements.txt
COPY server/__init__.py /app/server/
COPY server/Server /app/server/Server
COPY client/Scripts /app/client/Scripts
COPY client/Modules /app/client/Modules
COPY client/Config/Applications.json /app/client/Config/Applications.json
COPY client/InstallAgent.bat client/CollectDiagnostics.bat /app/client/
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "server.Server.server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
