# MCP-сервер для семантического поиска по коду 1С

MCP-сервер для семантического поиска по коду и метаданным конфигураций 1С с использованием RAG-подхода. Поддерживает основную конфигурацию и расширения.

## Возможности

- **Гибридный поиск**: комбинация векторного поиска (эмбеддинги) и BM25
- **Поддержка расширений**: объединение основной конфигурации и расширений
- **Умное разбиение**: чанкинг с учетом структуры BSL (процедуры/функции)
- **Кэширование**: LRU-кэш эмбеддингов для ускорения повторных запросов
- **Контекстное расширение**: автоматическое добавление соседних чанков
- **MCP-совместимость**: интеграция с любыми MCP-клиентами

## Структура проекта

```
/workspace
├── src/
│   ├── main.py           # MCP-сервер и инструменты
│   ├── parser.py         # Парсер отчетов и файлов 1С
│   ├── chunker.py        # Разбиение на чанки
│   └── vector_search.py  # Векторный поиск
├── requirements.txt      # Зависимости Python
├── .env.example          # Пример конфигурации
└── README.md            # Этот файл
```

## Установка

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 2. Подготовка данных

Выгрузите из 1С:
- **Отчет по конфигурации**: Конфигурация → Отчет по конфигурации → Сохранить как `ОтчетПоКонфигурации.txt`
- **Файлы конфигурации**: Конфигурация → Выгрузить в файлы

Для расширений повторите те же действия в папках расширений.

Пример структуры:
```
C:\1С\1C_MCP\
├── Base\
│   ├── ОтчетПоКонфигурации.txt
│   └── Files\              # Выгруженные файлы
├── Extension_Изменения\
│   ├── ОтчетПоКонфигурации.txt
│   └── Files\              # Файлы расширения
```

### 3. Настройка окружения

Скопируйте `.env.example` в `.env` и настройте параметры:

```bash
cp .env.example .env
```

#### Основные параметры:

| Параметр | Описание | Пример |
|----------|----------|--------|
| `OPENAI_API_BASE` | URL API для эмбеддингов | `http://localhost:1234/v1` |
| `OPENAI_API_KEY` | API ключ | `lm-studio` |
| `OPENAI_MODEL` | Модель эмбеддингов | `Qwen3-Embedding-4B` |
| `CHROMA_PERSIST_DIR` | Путь к базе ChromaDB | `./chroma_db` |
| `CHUNK_SIZE` | Размер чанка | `1000` |
| `BM25_ALPHA` | Вес BM25 в поиске (0-1) | `0.5` |

## Запуск

### Локальный запуск

```bash
python -m src.main
```

### Использование с вашей конфигурацией

После запуска сервера используйте MCP-инструменты:

1. **Индексация конфигурации**:
```json
{
  "tool": "index_configuration",
  "arguments": {
    "base_path": "C:/1С/1C_MCP/Base",
    "extension_paths": ["C:/1С/1C_MCP/Extension_Изменения"],
    "reset": false
  }
}
```

2. **Поиск по коду**:
```json
{
  "tool": "search_code",
  "arguments": {
    "query": "как создается документ реализации",
    "top_k": 10
  }
}
```

3. **Информация об объекте**:
```json
{
  "tool": "get_object_info",
  "arguments": {
    "object_name": "Справочник.Номенклатура"
  }
}
```

4. **Список объектов**:
```json
{
  "tool": "list_objects",
  "arguments": {
    "object_type": "Catalog"
  }
}
```

## Доступные MCP-инструменты

### `search_code`
Семантический поиск по коду и метаданным.

**Параметры:**
- `query` (string): Поисковый запрос
- `top_k` (int, optional): Количество результатов (по умолчанию 10)
- `include_metadata` (bool, optional): Включать метаданные

### `get_object_info`
Информация об объекте метаданных.

**Параметры:**
- `object_name` (string): Имя объекта

### `list_objects`
Список объектов конфигурации.

**Параметры:**
- `object_type` (string, optional): Тип объекта (Catalog, Document и т.д.)

### `index_configuration`
Индексация конфигурации и расширений.

**Параметры:**
- `base_path` (string): Путь к основной конфигурации
- `extension_paths` (list[string], optional): Пути к расширениям
- `reset` (bool, optional): Сбросить индекс

### `get_index_stats`
Статистика текущего индекса.

### `reset_index`
Сброс индекса.

## Рекомендации

### Для локальных моделей (LM Studio)

1. Установите LM Studio
2. Загрузите модель эмбеддингов (например, Qwen3-Embedding-4B)
3. Запустите локальный сервер на порту 1234
4. В `.env` укажите:
   ```
   OPENAI_API_BASE=http://localhost:1234/v1
   OPENAI_API_KEY=lm-studio
   OPENAI_MODEL=Qwen3-Embedding-4B
   ```

### Для облачных моделей (OpenRouter)

1. Получите ключ на openrouter.ai
2. В `.env` укажите:
   ```
   OPENAI_API_BASE=https://openrouter.ai/api
   OPENAI_API_KEY=sk-or-...
   OPENAI_MODEL=qwen/qwen3-embedding-8b
   ```

### Оптимизация производительности

- Увеличьте `EMBEDDING_CACHE_SIZE` для больших конфигураций
- Настройте `CHUNK_SIZE` под размер типовых процедур (800-1500)
- Используйте `BM25_ALPHA=0.3-0.5` для лучшего баланса
- Включите `ENABLE_RERANKER=true` для повышения точности

## Docker (опционально)

Для контейнеризации создайте `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

EXPOSE 8000

CMD ["python", "-m", "src.main"]
```

Запуск:
```bash
docker run -d -p 8000:8000 \
  --name 1c_mcp_search \
  -e OPENAI_API_BASE=http://host.docker.internal:1234/v1 \
  -e OPENAI_API_KEY=lm-studio \
  -e OPENAI_MODEL=Qwen3-Embedding-4B \
  -v C:/1С/1C_MCP/Base:/app/base \
  -v C:/1С/1C_MCP/Extension_Изменения:/app/extension \
  -v chroma_data:/app/chroma_db \
  1c_mcp_search
```

## Поддержка расширений

Сервер автоматически объединяет:
- Основную конфигурацию
- Все указанные расширения
- Дополнительные реквизиты из расширений
- Модифицированные объекты

При поиске результаты помечаются источником (`base` или имя расширения).

## Лицензия

MIT
