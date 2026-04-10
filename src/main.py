"""
MCP-сервер для семантического поиска по коду и метаданным 1С.
Поддерживает основную конфигурацию и расширения.
"""
import os
import sys
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

# Добавляем src в path
sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP
from parser import ConfigMetadataParser, CodeFileLoader, ExtensionMerger
from chunker import BSLChunker, MetadataChunker
from vector_search import VectorSearchEngine

# Загружаем переменные окружения
load_dotenv()

# Инициализация MCP сервера
mcp = FastMCP("1C Code Metadata Search")

# Глобальные переменные
search_engine: Optional[VectorSearchEngine] = None
is_indexed = False


def initialize_engine():
    """Инициализирует поисковый движок."""
    global search_engine
    
    if search_engine is not None:
        return search_engine
    
    # Чтение настроек из environment variables
    persist_dir = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    api_base = os.getenv("OPENAI_API_BASE", "http://localhost:1234/v1")
    api_key = os.getenv("OPENAI_API_KEY", "lm-studio")
    model = os.getenv("OPENAI_MODEL", "Qwen3-Embedding-4B")
    cache_size = int(os.getenv("EMBEDDING_CACHE_SIZE", "256"))
    bm25_alpha = float(os.getenv("BM25_ALPHA", "0.5"))
    
    search_engine = VectorSearchEngine(
        persist_directory=persist_dir,
        api_base=api_base,
        api_key=api_key,
        model=model,
        cache_size=cache_size,
        bm25_alpha=bm25_alpha
    )
    
    return search_engine


@mcp.tool()
def search_code(
    query: str,
    top_k: int = 10,
    include_metadata: bool = True
) -> List[Dict[str, Any]]:
    """
    Выполняет семантический поиск по коду и метаданным 1С.
    
    Args:
        query: Поисковый запрос (естественный язык)
        top_k: Количество результатов (по умолчанию 10)
        include_metadata: Включать ли метаданные в результаты
    
    Returns:
        Список найденных чанков с контекстом
    """
    engine = initialize_engine()
    
    if not is_indexed:
        return [{"error": "Индекс еще не создан. Выполните index_configuration сначала."}]
    
    # Чтение дополнительных параметров
    enable_reranker = os.getenv("ENABLE_RERANKER", "false").lower() == "true"
    min_score = float(os.getenv("MIN_SCORE_THRESHOLD", "0.15"))
    context_expansion = os.getenv("CONTEXT_EXPANSION", "siblings")
    
    results = engine.search(
        query=query,
        top_k=top_k,
        enable_reranker=enable_reranker,
        min_score_threshold=min_score,
        context_expansion=context_expansion
    )
    
    # Форматируем результаты
    formatted_results = []
    for result in results:
        formatted = {
            "content": result['content'],
            "score": result.get('hybrid_score', 0.0),
            "vector_score": result.get('vector_score', 0.0),
            "bm25_score": result.get('bm25_score', 0.0),
            "location": {
                "file": result['metadata'].get('file_path', ''),
                "object_type": result['metadata'].get('object_type', ''),
                "object_name": result['metadata'].get('object_name', ''),
                "lines": f"{result['metadata'].get('start_line', 0)}-{result['metadata'].get('end_line', 0)}"
            },
            "is_metadata": result['metadata'].get('is_metadata', False),
            "source": result['metadata'].get('source', 'base')
        }
        formatted_results.append(formatted)
    
    return formatted_results


@mcp.tool()
def get_object_info(object_name: str) -> Dict[str, Any]:
    """
    Получает информацию об объекте метаданных по имени.
    
    Args:
        object_name: Имя объекта (например, "Справочник.Номенклатура")
    
    Returns:
        Информация об объекте включая реквизиты и модули
    """
    engine = initialize_engine()
    
    # Поиск в индексе
    results = engine.search(
        query=f"объект метаданных {object_name}",
        top_k=5,
        min_score_threshold=0.1
    )
    
    # Фильтруем результаты по имени объекта
    object_results = []
    for result in results:
        meta_name = result['metadata'].get('object_name', '')
        if object_name.lower() in meta_name.lower() or meta_name.lower() in object_name.lower():
            object_results.append({
                "name": meta_name,
                "type": result['metadata'].get('object_type', ''),
                "file": result['metadata'].get('file_path', ''),
                "content_preview": result['content'][:500] + "..." if len(result['content']) > 500 else result['content']
            })
    
    if not object_results:
        return {"error": f"Объект '{object_name}' не найден"}
    
    return {
        "query": object_name,
        "results": object_results,
        "total_found": len(object_results)
    }


@mcp.tool()
def list_objects(object_type: Optional[str] = None) -> List[Dict[str, str]]:
    """
    Возвращает список объектов метаданных.
    
    Args:
        object_type: Тип объекта (Catalog, Document, CommonModule и т.д.)
    
    Returns:
        Список объектов с типами и именами
    """
    engine = initialize_engine()
    
    # Поиск всех объектов
    results = engine.search(
        query="список объектов метаданных структура конфигурации",
        top_k=100,
        min_score_threshold=0.1
    )
    
    objects = {}
    for result in results:
        if result['metadata'].get('is_metadata', False):
            obj_type = result['metadata'].get('object_type', 'Unknown')
            obj_name = result['metadata'].get('object_name', 'Unknown')
            
            key = f"{obj_type}.{obj_name}"
            if key not in objects:
                objects[key] = {
                    "type": obj_type,
                    "name": obj_name,
                    "source": result['metadata'].get('source', 'base')
                }
    
    # Фильтрация по типу если указано
    if object_type:
        filtered = {k: v for k, v in objects.items() if v['type'] == object_type}
        return list(filtered.values())
    
    return list(objects.values())


@mcp.tool()
def index_configuration(
    base_path: str,
    extension_paths: Optional[List[str]] = None,
    reset: bool = False
) -> Dict[str, Any]:
    """
    Индексирует конфигурацию 1С и расширения.
    
    Args:
        base_path: Путь к основной конфигурации (где лежит Report.txt и файлы)
        extension_paths: Список путей к расширениям
        reset: Сбросить ли существующий индекс
    
    Returns:
        Статистика индексации
    """
    global search_engine, is_indexed
    
    engine = initialize_engine()
    
    if reset:
        print("Сброс существующего индекса...")
        engine.reset()
    
    merger = ExtensionMerger()
    bsl_chunker = BSLChunker(
        chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP_CODE", "100"))
    )
    metadata_chunker = MetadataChunker(
        chunk_size=int(os.getenv("CHUNK_SIZE", "800")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP_TEXT", "200"))
    )
    
    total_chunks = 0
    stats = {"base": {}, "extensions": {}}
    
    # Обработка базовой конфигурации
    print(f"Обработка базовой конфигурации: {base_path}")
    base_path = Path(base_path)
    
    # Поиск отчета
    report_file = None
    for pattern in ["ОтчетПоКонфигурации.txt", "Report.txt", "report.txt"]:
        if (base_path / pattern).exists():
            report_file = base_path / pattern
            break
    
    if not report_file:
        raise FileNotFoundError(f"Отчет по конфигурации не найден в {base_path}")
    
    # Парсинг отчета
    parser = ConfigMetadataParser(str(report_file))
    base_metadata = parser.parse_report()
    
    # Загрузка файлов кода
    code_loader = CodeFileLoader(str(base_path))
    base_files = code_loader.load_all_files()
    
    # Добавление в merger
    merger.add_base_config(base_metadata, base_files)
    stats["base"] = {
        "objects": len(base_metadata.get('objects', [])),
        "files": len(base_files)
    }
    
    # Обработка расширений
    if extension_paths:
        for ext_path in extension_paths:
            ext_path = Path(ext_path)
            print(f"Обработка расширения: {ext_path}")
            
            # Поиск отчета
            ext_report_file = None
            for pattern in ["ОтчетПоКонфигурации.txt", "Report.txt", "report.txt"]:
                if (ext_path / pattern).exists():
                    ext_report_file = ext_path / pattern
                    break
            
            if ext_report_file:
                ext_parser = ConfigMetadataParser(str(ext_report_file))
                ext_metadata = ext_parser.parse_report()
                
                ext_code_loader = CodeFileLoader(str(ext_path))
                ext_files = ext_code_loader.load_all_files()
                
                merger.add_extension(ext_path.name, ext_metadata, ext_files)
                stats["extensions"][ext_path.name] = {
                    "objects": len(ext_metadata.get('objects', [])),
                    "files": len(ext_files)
                }
    
    # Получение объединенных данных
    merged_metadata = merger.get_merged_metadata()
    all_files = merger.get_all_files()
    
    print(f"Всего объектов после объединения: {merged_metadata['total_count']}")
    print(f"Всего файлов: {len(all_files)}")
    
    # Чанкинг метаданных
    print("Чанкинг метаданных...")
    metadata_chunks = metadata_chunker.chunk_metadata(merged_metadata, source="merged")
    total_chunks += len(metadata_chunks)
    
    # Чанкинг кода
    print("Чанкинг кода...")
    code_chunks = []
    batch_size = int(os.getenv("INDEX_BATCH_SIZE", "25"))
    
    for i, file_data in enumerate(all_files):
        chunks = bsl_chunker.chunk_file(file_data)
        code_chunks.extend(chunks)
        
        if (i + 1) % batch_size == 0:
            print(f"Обработано файлов: {i + 1}/{len(all_files)}")
    
    total_chunks += len(code_chunks)
    print(f"Всего чанков: {total_chunks}")
    
    # Добавление в индекс
    print("Добавление чанков в индекс...")
    engine.add_chunks(metadata_chunks)
    engine.add_chunks(code_chunks)
    
    is_indexed = True
    
    return {
        "status": "success",
        "total_chunks": total_chunks,
        "metadata_chunks": len(metadata_chunks),
        "code_chunks": len(code_chunks),
        "statistics": stats,
        "merged_objects": merged_metadata['total_count'],
        "extensions_count": merged_metadata.get('extensions_count', 0)
    }


@mcp.tool()
def get_index_stats() -> Dict[str, Any]:
    """
    Возвращает статистику текущего индекса.
    
    Returns:
        Статистика индекса
    """
    engine = initialize_engine()
    
    stats = engine.get_stats()
    stats["is_indexed"] = is_indexed
    
    return stats


@mcp.tool()
def reset_index() -> Dict[str, str]:
    """
    Сбрасывает текущий индекс.
    
    Returns:
        Статус операции
    """
    global search_engine, is_indexed
    
    engine = initialize_engine()
    engine.reset()
    is_indexed = False
    
    return {"status": "success", "message": "Индекс сброшен"}


if __name__ == "__main__":
    # Запуск MCP сервера
    mcp.run()
