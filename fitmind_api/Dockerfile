FROM python:3.11-slim

# Directorio de trabajo dentro del contenedor
WORKDIR /app

# Instalar dependencias del sistema que necesita psycopg2
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copiar e instalar dependencias Python primero
# (si solo cambia el código pero no requirements.txt, Docker reutiliza esta capa en caché)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el resto del código
COPY . .

# Puerto que expone el servicio
EXPOSE 8000

# Comando para arrancar la API
# --host 0.0.0.0 → escuchar en todas las interfaces (necesario en Docker)
# --workers 2    → 2 procesos para manejar requests concurrentes
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
