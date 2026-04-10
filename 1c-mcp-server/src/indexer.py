"""
Модуль для индексации кода и метаданных 1С в ChromaDB
"""
import os
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from tqdm import tqdm
import chromadb
from chromadb.config import Settings as ChromaSettings

from .config import settings
from .chunker import create_chunker, Chunk
from .embedding import embedding_service


class Indexer:
    """Сервис для индексации кода и метаданных"""
    
    def __init__(self):
        # Инициализация ChromaDB
        self.client = chromadb.PersistentClient(
            path=settings.chroma_db_path,
            settings=ChromaSettings(
                anonymized_telemetry=False
            )
        )
        
        # Коллекции
        self.code_collection = None
        self.metadata_collection = None
        
        if settings.reset_database:
            self._reset_collections()
        
        self._ensure_collections()
    
    def _reset_collections(self):
        """Удалить существующие коллекции"""
        try:
            existing = self.client.list_collections()
            for coll in existing:
                self.client.delete_collection(coll.name)
        except Exception as e:
            print(f"Предупреждение при удалении коллекций: {e}")
    
    def _ensure_collections(self):
        """Создать коллекции если не существуют"""
        try:
            self.code_collection = self.client.get_or_create_collection(
                name="1c_code",
                metadata={"description": "Код 1С BSL"}
            )
        except Exception as e:
            print(f"Ошибка создания коллекции кода: {e}")
            self.code_collection = None
        
        try:
            self.metadata_collection = self.client.get_or_create_collection(
                name="1c_metadata",
                metadata={"description": "Метаданные 1С"}
            )
        except Exception as e:
            print(f"Ошибка создания коллекции метаданных: {e}")
            self.metadata_collection = None
    
    async def index_code_files(self):
        """Индексировать все файлы кода"""
        if not self.code_collection:
            raise RuntimeError("Коллекция для кода не инициализирована")
        
        code_path = Path(settings.code_path)
        if not code_path.exists():
            raise FileNotFoundError(f"Путь к коду не найден: {code_path}")
        
        # Найти все файлы .bsl
        bsl_files = list(code_path.rglob("*.bsl"))
        
        # Также искать файлы модулей в других форматах
        module_files = []
        for pattern in ["*.txt", "*.md"]:
            module_files.extend(code_path.rglob(pattern))
        
        all_files = bsl_files + module_files
        
        if not all_files:
            print("Файлы кода не найдены")
            return
        
        print(f"Найдено файлов для индексации: {len(all_files)}")
        
        chunker = create_chunker(
            file_type='bsl',
            chunk_size=settings.chunk_size,
            overlap=settings.chunk_overlap_code
        )
        
        total_chunks = 0
        
        for file_path in tqdm(all_files, desc="Индексация кода"):
            try:
                await self._index_file(file_path, chunker, is_code=True)
                total_chunks += 1
            except Exception as e:
                print(f"Ошибка индексации файла {file_path}: {e}")
        
        print(f"Проиндексировано файлов: {len(all_files)}, чанков: {total_chunks}")
    
    async def index_metadata_file(self):
        """Индексировать файл отчета по метаданным"""
        if not self.metadata_collection:
            raise RuntimeError("Коллекция для метаданных не инициализирована")
        
        metadata_path = Path(settings.metadata_path)
        
        # Найти файл отчета
        report_file = None
        if metadata_path.is_file():
            report_file = metadata_path
        else:
            for pattern in ["*.txt", "Report.txt", "report.txt"]:
                found = list(metadata_path.glob(pattern))
                if found:
                    report_file = found[0]
                    break
        
        if not report_file or not report_file.exists():
            print(f"Файл метаданных не найден: {metadata_path}")
            return
        
        print(f"Индексация метаданных из: {report_file}")
        
        chunker = create_chunker(
            file_type='text',
            chunk_size=settings.chunk_size,
            overlap=settings.chunk_overlap_text
        )
        
        try:
            await self._index_file(report_file, chunker, is_code=False)
            print("Индексация метаданных завершена")
        except Exception as e:
            print(f"Ошибка индексации метаданных: {e}")
    
    async def _index_file(self, file_path: Path, chunker, is_code: bool = True):
        """Индексировать отдельный файл"""
        # Прочитать файл
        content = file_path.read_text(encoding='utf-8')
        
        # Разбить на чанки
        rel_path = str(file_path.relative_to(
            settings.code_path if is_code else settings.metadata_path
        ))
        
        metadata = {
            "file_path": rel_path,
            "file_name": file_path.name,
            "type": "code" if is_code else "metadata"
        }
        
        if is_code and hasattr(chunker, 'chunk_code'):
            chunks = chunker.chunk_code(content, rel_path)
        else:
            chunks = chunker.chunk_text(content, metadata)
        
        if not chunks:
            return
        
        # Получить эмбеддинги для чанков
        texts = [chunk.content for chunk in chunks]
        
        # Обработка пакетами
        batch_size = settings.index_batch_size
        
        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i + batch_size]
            batch_chunks = chunks[i:i + batch_size]
            
            # Получить эмбеддинги
            embeddings = await embedding_service.get_embeddings_batch(batch_texts)
            
            # Подготовить метаданные для каждого чанка
            metadatas = []
            for chunk in batch_chunks:
                chunk_meta = {
                    "file_path": chunk.metadata.get("file_path", rel_path),
                    "file_name": file_path.name,
                    "type": chunk.metadata.get("type", "code" if is_code else "metadata"),
                    "line_start": chunk.start_line,
                    "line_end": chunk.end_line
                }
                
                # Добавить имя процедуры если есть
                if "name" in chunk.metadata:
                    chunk_meta["procedure_name"] = chunk.metadata["name"]
                
                metadatas.append(chunk_meta)
            
            # IDs для чанков
            ids = [
                f"{rel_path}_{i + j}_{chunk.start_line}"
                for j, chunk in enumerate(batch_chunks)
            ]
            
            # Добавить в коллекцию
            collection = self.code_collection if is_code else self.metadata_collection
            
            if collection:
                collection.add(
                    documents=[chunk.content for chunk in batch_chunks],
                    embeddings=embeddings,
                    metadatas=metadatas,
                    ids=ids
                )
    
    async def search_code(
        self,
        query: str,
        limit: int = 5,
        filter_dict: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Поиск по коду"""
        if not self.code_collection:
            return []
        
        # Получить эмбеддинг запроса
        query_embedding = await embedding_service.get_embedding(query)
        
        # Поиск
        results = self.code_collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            where=filter_dict,
            include=["documents", "metadatas", "distances"]
        )
        
        # Форматировать результаты
        formatted = []
        if results['documents'] and results['documents'][0]:
            for i, doc in enumerate(results['documents'][0]):
                result = {
                    "content": doc,
                    "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                    "distance": results['distances'][0][i] if results['distances'] else 0.0,
                    "score": 1.0 / (1.0 + (results['distances'][0][i] if results['distances'] else 1.0))
                }
                formatted.append(result)
        
        return formatted
    
    async def search_metadata(
        self,
        query: str,
        limit: int = 5,
        filter_dict: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Поиск по метаданным"""
        if not self.metadata_collection:
            return []
        
        # Получить эмбеддинг запроса
        query_embedding = await embedding_service.get_embedding(query)
        
        # Поиск
        results = self.metadata_collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            where=filter_dict,
            include=["documents", "metadatas", "distances"]
        )
        
        # Форматировать результаты
        formatted = []
        if results['documents'] and results['documents'][0]:
            for i, doc in enumerate(results['documents'][0]):
                result = {
                    "content": doc,
                    "metadata": results['metadatas'][0][i] if results['metadatas'] else {},
                    "distance": results['distances'][0][i] if results['distances'] else 0.0,
                    "score": 1.0 / (1.0 + (results['distances'][0][i] if results['distances'] else 1.0))
                }
                formatted.append(result)
        
        return formatted


# Глобальный экземпляр индексера
indexer = Indexer()
