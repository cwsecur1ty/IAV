# Throwaway stand-in for the iav-solver image (lab-format §6), for testing slice 1B labs without the stack.
# Build: docker build -f spikes/phase1b/labtest/solver.Dockerfile -t localhost/iav-labtest-solver:dev spikes/phase1b/labtest
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY solver/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --require-hashes -r /tmp/requirements.txt
USER 10001:10001
WORKDIR /tmp
