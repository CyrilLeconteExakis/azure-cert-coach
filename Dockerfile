# Dockerfile – Azure Cert Coach
# Image unique utilisée par le Container App (UI) ET le Container Apps Job (ingestion)
# La commande est différente selon le use case :
#   - UI       : CMD ["streamlit", "run", "src/app.py", ...]
#   - Job      : CMD ["python", "scripts/ingest_docs.py", "--cert", "ALL"]

FROM python:3.11-slim

# Répertoire de travail dans le conteneur
WORKDIR /app

# Installer les dépendances système minimales
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copier les dépendances en premier (cache Docker optimal)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copier le code source
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY data/ ./data/

# Port exposé par Streamlit
EXPOSE 8501

# Commande par défaut : UI Streamlit
# Le Container Apps Job override cette commande dans sa définition Bicep
CMD ["streamlit", "run", "src/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
