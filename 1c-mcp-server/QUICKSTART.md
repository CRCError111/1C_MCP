# Руководство по быстрому запуску

## 1. Подготовка данных из 1С

### Шаг 1.1: Выгрузка отчета по метаданным
1. Откройте Конфигуратор 1С
2. Меню: **Конфигурация → Отчет по конфигурации**
3. Сохраните отчет в файл `Report.txt`

### Шаг 1.2: Выгрузка файлов кода
1. В Конфигураторе: **Конфигурация → Выгрузить в файлы**
2. Выберите папку для выгрузки (например, `E:\1C_Export\Files`)
3. Дождитесь завершения выгрузки

### Шаг 1.3: Организация файлов
Создайте структуру папок:
```
1c-mcp-server/
├── data/
│   ├── metadata/
│   │   └── Report.txt          # Отчет по метаданным
│   └── code/
│       ├── Catalogs/           # Справочники (опционально)
│       ├── Documents/          # Документы (опционально)
│       ├── CommonModules/      # Общие модули
│       ├── DataProcessors/     # Обработки
│       └── Reports/            # Отчёты
```

**Совет:** Удалите ненужные папки для экономии места:
```bash
# Пример для PowerShell
Remove-Item -Recurse -Force "data/code/Catalogs"
Remove-Item -Recurse -Force "data/code/Documents"
```

## 2. Настройка окружения

### Шаг 2.1: Установка Python зависимостей
```bash
cd 1c-mcp-server
pip install -r requirements.txt
```

### Шаг 2.2: Создание файла .env
```bash
cp .env.example .env
```

Отредактируйте `.env` и укажите:
```env
LICENSE_KEY=your_license_key
METADATA_PATH=./data/metadata
CODE_PATH=./data/code

# Для локальной модели (LM Studio)
OPENAI_API_BASE=http://localhost:1234/v1
OPENAI_API_KEY=lm-studio
OPENAI_MODEL=Qwen3-Embedding-4B
```

## 3. Запуск embedding-модели (опционально)

### Вариант A: LM Studio (локально)
1. Скачайте [LM Studio](https://lmstudio.ai/)
2. Загрузите модель эмбеддингов (например, Qwen3-Embedding-4B)
3. Запустите локальный сервер на порту 1234

### Вариант B: OpenRouter (облако)
В `.env` укажите:
```env
OPENAI_API_BASE=https://openrouter.ai/api
OPENAI_API_KEY=your_openrouter_key
OPENAI_MODEL=qwen/qwen3-embedding-8b
```

## 4. Запуск сервера

### Локальный запуск
```bash
python -m src.main
```

Сервер запустится на `http://localhost:8000`

### Запуск через Docker
```bash
# Сборка образа
docker build -t 1c-mcp-server .

# Запуск контейнера
docker run -d -p 8000:8000 \
  --name 1c_mcp_server \
  -e LICENSE_KEY=your_license_key \
  -e METADATA_PATH=/app/data/metadata \
  -e CODE_PATH=/app/data/code \
  -v $(pwd)/data/metadata:/app/data/metadata \
  -v $(pwd)/data/code:/app/data/code \
  -v $(pwd)/chroma_db:/app/chroma_db \
  1c-mcp-server
```

## 5. Проверка работы

### Проверка здоровья
```bash
curl http://localhost:8000/health
```

### Поиск по коду
```bash
curl -X POST http://localhost:8000/search/code \
  -H "Content-Type: application/json" \
  -d '{
    "query": "как провести документ реализации",
    "limit": 5
  }'
```

### Поиск по метаданным
```bash
curl -X POST http://localhost:8000/search/metadata \
  -H "Content-Type: application/json" \
  -d '{
    "query": "справочник номенклатура",
    "limit": 5
  }'
```

### Статистика коллекций
```bash
curl http://localhost:8000/collections/stats
```

## 6. Использование через MCP-клиент

Добавьте сервер в конфигурацию вашего MCP-клиента:

```json
{
  "mcpServers": {
    "1c-code-search": {
      "url": "http://localhost:8000",
      "tools": ["search_code", "search_metadata", "index_data"]
    }
  }
}
```

## 7. Переиндексация

Если вы обновили код 1С, выполните переиндексацию:

```bash
curl -X POST http://localhost:8000/index \
  -H "Content-Type: application/json" \
  -d '{
    "index_code": true,
    "index_metadata": true
  }'
```

Или с флагом сброса базы:
```env
RESET_DATABASE=true
```

## 8. Настройка производительности

### Оптимизация размера чанков
```env
CHUNK_SIZE=1000          # Уменьшите для более детального поиска
CHUNK_OVERLAP_CODE=100   # Увеличьте для лучшего контекста
```

### Кэширование эмбеддингов
```env
EMBEDDING_CACHE_SIZE=256  # Увеличьте для частых запросов
```

### Гибридный поиск
```env
ENABLE_RERANKER=true     # Включите для улучшения релевантности
BM25_ALPHA=0.5           # Баланс между BM25 и векторным поиском
```

## Troubleshooting

### Ошибка подключения к API эмбеддингов
- Проверьте, что embedding-сервер запущен
- Убедитесь, что URL правильный в `.env`

### Файлы не индексируются
- Проверьте пути в `.env`
- Убедитесь, что файлы имеют расширение `.bsl` или `.txt`

### Медленный поиск
- Уменьшите `CHUNK_SIZE`
- Включите кэширование (`EMBEDDING_CACHE_SIZE`)
- Используйте локальную модель вместо облачной
