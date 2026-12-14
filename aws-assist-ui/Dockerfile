FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /app
COPY aws-assist-ui/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY aws-assist-ui/*.py /app/
COPY aws-assist-ui/index.html /app/
COPY aws-assist-ui/schema.sql /app/
COPY docs/ /app/corpus/docs/
COPY README.md /app/corpus/README.md
COPY aws-assist-ui/README.md /app/corpus/aws-assist-ui/README.md
COPY aws-assist-ui/notes/ /app/corpus/aws-assist-ui/notes/
COPY pod-inspector/README.md /app/corpus/pod-inspector/README.md
COPY pod-inspector/aws.py /app/aws.py
COPY pod-inspector/jsonlog.py /app/jsonlog.py
USER 65534
CMD ["python", "-B", "/app/app.py"]
