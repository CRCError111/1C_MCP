FROM python:3.11-slim

WORKDIR /app

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Копирование requirements
COPY requirements.txt .

# Установка Python зависимостей
RUN pip install --no-cache-dir -r requirements.txt

# Копирование исходного кода
COPY src/ ./src/

# Создание директорий для данных
RUN mkdir -p /app/data/metadata /app/data/code /app/chroma_db

# Переменные окружения по умолчанию
ENV PYTHONPATH=/app
ENV HOST=0.0.0.0
ENV PORT=8000

# Экспорт порта
EXPOSE 8000

# Команда запуска
CMD ["python", "-m", "src.main"]
