# skyforge-ssrf / web — a deliberately vulnerable Flask link-preview app. Fictional data only.
# No flags live in this service, so there is no consume-and-scrub entrypoint.
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --require-hashes -r /tmp/requirements.txt
COPY app/ /app/
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "/app/preview.py"]
