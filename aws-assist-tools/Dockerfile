FROM python:3.13.18-slim
WORKDIR /
COPY aws-assist-tools/requirements.txt /aws-assist-tools/requirements.txt
RUN pip install --no-cache-dir -r aws-assist-tools/requirements.txt
COPY aws-assist-tools/server.py /app/server.py
COPY pod-inspector/jsonlog.py /app/jsonlog.py
USER 65534
CMD ["python", "-B", "/app/server.py"]
