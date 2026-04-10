"""
Точка входа приложения
"""
import asyncio
import uvicorn
from .config import settings
from .indexer import indexer


def main():
    """Запуск сервера"""
    print("=" * 60)
    print("1C Code Metadata Search MCP Server")
    print("=" * 60)
    print(f"Хост: {settings.host}")
    print(f"Порт: {settings.port}")
    print(f"Путь к метаданным: {settings.metadata_path}")
    print(f"Путь к коду: {settings.code_path}")
    print(f"Модель эмбеддингов: {settings.openai_model}")
    print("=" * 60)
    
    # Запуск индексации при старте (если нужно)
    if settings.index_code or settings.index_metadata:
        print("\nЗапуск первоначальной индексации...")
        try:
            asyncio.run(run_initial_indexing())
            print("Индексация завершена!\n")
        except Exception as e:
            print(f"Ошибка при индексации: {e}\n")
    
    # Запуск сервера
    print("Запуск сервера...\n")
    uvicorn.run(
        "src.server:app",
        host=settings.host,
        port=settings.port,
        reload=False
    )


async def run_initial_indexing():
    """Выполнить первоначальную индексацию"""
    tasks = []
    
    if settings.index_code:
        tasks.append(indexer.index_code_files())
    
    if settings.index_metadata:
        tasks.append(indexer.index_metadata_file())
    
    if tasks:
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    main()
