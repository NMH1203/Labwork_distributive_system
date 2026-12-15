FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    glusterfs-server \
    glusterfs-client \
    fio \
    python3 \
    attr \
    iputils-ping \
    iproute2 \
    procps \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /bricks/gv0 /mnt/glusterfs /var/run/gluster /var/log/glusterfs /opt/scripts /opt/results

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY scripts/ /opt/scripts/
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh /opt/scripts/*.sh /opt/scripts/*.py \
    && chmod +x /usr/local/bin/entrypoint.sh /opt/scripts/*.sh /opt/scripts/*.py

EXPOSE 24007 24008 49152-49160

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
