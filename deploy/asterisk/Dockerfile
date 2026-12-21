FROM ubuntu:24.04
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends asterisk python3 \
    && rm -rf /var/lib/apt/lists/*
COPY run.py /usr/local/bin/openalfred-sip.py
CMD ["python3", "-u", "/usr/local/bin/openalfred-sip.py"]
