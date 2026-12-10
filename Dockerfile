FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server util-linux && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* && mkdir -p /run/sshd /run/secrets
RUN groupadd trainer && useradd -m -s /bin/sh -G trainer f5trainee && useradd -M -s /usr/sbin/nologin -G trainer instructor && passwd -d f5trainee
WORKDIR /opt/f5trainer
COPY pyproject.toml ./
COPY simulator simulator
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir . 'gunicorn>=25.3,<26'
COPY scenarios scenarios
COPY deployment/container/ /opt/f5trainer/container/
RUN chmod -R a+rX scenarios simulator container && chmod 755 container/start container/login
EXPOSE 22 8080
VOLUME ["/data"]
ENTRYPOINT ["/opt/f5trainer/container/start"]
