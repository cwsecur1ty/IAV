# iav-solver: the image lab solvers run in (lab-format §6), on the instance network only, never from the host.
# Built locally by `iav up` (profile `images`); nothing is pushed. Client libraries are hash-pinned.
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --require-hashes -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
USER 10001:10001
WORKDIR /tmp
ENTRYPOINT ["python"]
