FROM python:3.13-slim AS app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY app app
RUN useradd --system --no-create-home cockpit
USER cockpit
EXPOSE 8080
# Ein Prozess mit mehreren Threads genügt. Ohne Zugriffsprotokoll: Darin stünden die Links zum Setzen des Passworts
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--worker-class", "gthread", "--threads", "8", "--worker-tmp", "/dev/shm", "--no-control-socket", "app:create_app()"]

FROM app AS test
USER root
RUN pip install --no-cache-dir --disable-pip-version-check pytest aiosmtpd pypdf
COPY tests tests
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
