FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN python -m pip install --no-cache-dir pytest==9.2.0 iniconfig==2.3.1 packaging==26.4 pluggy==1.7.0 pygments==2.21.0
COPY check.py /opt/vulntrace/check.py
USER 65534:65534
WORKDIR /tmp
