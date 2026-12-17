FROM debian:bookworm-slim
ARG TARGETARCH
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install --no-install-recommends -y \
    bash bzip2 ca-certificates curl openjdk-17-jre perl iproute2 net-tools procps \
    x11vnc xvfb x11-utils xdg-utils openbox firefox-esr dbus-x11 socat python3 \
    fonts-dejavu-core libnss3 iptables util-linux && rm -rf /var/lib/apt/lists/*
COPY install-client.sh /opt/
RUN bash /opt/install-client.sh "$TARGETARCH" && useradd --uid 1000 --create-home operatorct
COPY policies.json /usr/share/firefox-esr/distribution/policies.json
COPY bitwarden.sh /opt/
RUN bash /opt/bitwarden.sh
COPY desktop.sh client.sh tunnel.py /opt/
ENTRYPOINT ["/bin/bash", "/opt/desktop.sh"]
