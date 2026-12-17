ARG BASE=python:3.12-slim
FROM ${BASE}@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ARG AGENT
COPY --chmod=0555 ${AGENT} /usr/local/bin/${AGENT}
COPY library /usr/local/lib/python3.12/site-packages
RUN printf '#!/usr/bin/env python3\nfrom embodiedosworld.connect.mcp import main\nmain()\n' > /usr/local/bin/eosworld && chmod 0555 /usr/local/bin/eosworld && ln -s eosworld /usr/local/bin/eow
COPY launch.py /opt/launch.py
ENV HOME=/trial AGENT=${AGENT} PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
WORKDIR /trial
ENTRYPOINT ["python", "/opt/launch.py"]
