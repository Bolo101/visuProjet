# Image de base légère
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# 1) Dépendances d'abord : cette couche est mise en cache tant que requirements.txt ne change pas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Code de l'application
COPY app.py pdf_export.py ./
COPY static ./static

# 3) Utilisateur non-root + dossier de données (monté en volume)
RUN useradd -m appuser && mkdir /data && chown appuser /data
USER appuser
ENV DATA_FILE=/data/data.json

EXPOSE 5000
# Serveur de production (1 worker : les données sont dans un fichier JSON)
CMD ["gunicorn", "-b", "0.0.0.0:5000", "-w", "1", "--threads", "4", "app:app"]
