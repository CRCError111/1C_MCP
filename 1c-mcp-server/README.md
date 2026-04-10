# 1C Code Metadata Search MCP Server

MCP-сервер для семантического поиска по коду и метаданным конфигураций 1С с использованием RAG-подхода.

## Возможности

- Семантический поиск по коду 1С (BSL)
- Поиск по метаданным конфигурации
- Гибридный поиск (BM25 + векторный поиск)
- Поддержка различных embedding-моделей (Qwen3, OpenAI, совместимые API)
- Реранкеринг результатов
- Кэширование эмбеддингов

## Требования

- Python 3.9+
- Docker (опционально, для контейнеризации)
- Выгруженные файлы конфигурации 1С

## Установка зависимостей

```bash
pip install -r requirements.txt
```

## Подготовка данных

1. В Конфигураторе 1С выполните:
   - **Конфигурация → Отчет по конфигурации** → сохраните в `.txt`
   - **Конфигурация → Выгрузить в файлы** → выберите папку

2. Структура файлов должна быть такой:
```
data/
├── metadata/
│   └── Report.txt          # Отчет по метаданным
└── code/
    ├── Catalogs/           # Справочники
    ├── Documents/          # Документы
    ├── CommonModules/      # Общие модули
    └── ...
```

## Конфигурация

Создайте файл `.env` или задайте переменные окружения:

### Обязательные параметры

```bash
LICENSE_KEY=your_license_key
METADATA_PATH=./data/metadata
CODE_PATH=./data/code
```

### Параметры подключения к API эмбеддингов

```bash
OPENAI_API_BASE=http://localhost:1234/v1  # LM Studio или другой совместимый сервер
OPENAI_API_KEY=lm-studio
OPENAI_MODEL=Qwen3-Embedding-4B
```

### Параметры индексации

```bash
RESET_DATABASE=false
INDEX_CODE=true
INDEX_METADATA=true
INDEX_HELP=true
INDEX_FORMS_SEMANTIC=true
INDEX_BATCH_SIZE=25
CHUNK_SIZE=1000
CHUNK_OVERLAP=100
CHUNK_OVERLAP_CODE=100
CHUNK_OVERLAP_TEXT=200
```

### Параметры поиска

```bash
ENABLE_RERANKER=false
BM25_ALPHA=0.5
CONTEXT_EXPANSION=siblings
MIN_SCORE_THRESHOLD=0.15
RERANKER_TOP_K=20
EMBEDDING_CACHE_SIZE=256
```

## Запуск

### Локальный запуск

```bash
python src/main.py
```

### Запуск через Docker

```bash
docker build -t 1c-mcp-server .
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

## Использование

Сервер предоставляет MCP-инструменты для:

1. **search_code** - семантический поиск по коду
2. **search_metadata** - поиск по метаданным
3. **get_object_info** - получение информации об объекте метаданных
4. **list_objects** - список объектов определенного типа

Пример запроса через MCP-клиент:

```json
{
  "method": "tools/call",
  "params": {
    "name": "search_code",
    "arguments": {
      "query": "как провести документ реализации",
      "limit": 5
    }
  }
}
```

## Архитектура

- **ChromaDB** - векторная база данных для хранения эмбеддингов
- **BM25** - полнотекстовый поиск для гибридного поиска
- **Embedding модель** - Qwen3, OpenAI или совместимая
- **Реранкер** - опциональное улучшение релевантности результатов

## Лицензия

MIT
