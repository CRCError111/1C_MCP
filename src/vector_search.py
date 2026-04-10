"""
Векторный поисковый движок с гибридным поиском (BM25 + векторы).
Использует ChromaDB для хранения эмбеддингов.
"""
import os
from typing import List, Dict, Optional, Tuple
from functools import lru_cache
import numpy as np
from openai import OpenAI
import chromadb
from chromadb.config import Settings

from .chunker import Chunk


class EmbeddingCache:
    """LRU-кэш для эмбеддингов."""
    
    def __init__(self, max_size: int = 256):
        self.max_size = max_size
        self.cache = {}
        self.access_order = []
    
    def get(self, key: str) -> Optional[List[float]]:
        if key in self.cache:
            # Перемещаем в конец списка доступа
            self.access_order.remove(key)
            self.access_order.append(key)
            return self.cache[key]
        return None
    
    def put(self, key: str, value: List[float]):
        if len(self.cache) >= self.max_size:
            # Удаляем наименее используемый элемент
            oldest = self.access_order.pop(0)
            del self.cache[oldest]
        
        self.cache[key] = value
        self.access_order.append(key)


class VectorSearchEngine:
    """Гибридный поисковый движок."""
    
    def __init__(
        self,
        persist_directory: str = "./chroma_db",
        api_base: str = "http://localhost:1234/v1",
        api_key: str = "lm-studio",
        model: str = "Qwen3-Embedding-4B",
        embedding_dimensions: Optional[int] = None,
        cache_size: int = 256,
        bm25_alpha: float = 0.5
    ):
        self.api_base = api_base
        self.api_key = api_key
        self.model = model
        self.bm25_alpha = bm25_alpha
        
        # Инициализация клиента OpenAI-совместимого API
        self.client = OpenAI(
            base_url=api_base,
            api_key=api_key
        )
        
        # Кэш эмбеддингов
        self.embedding_cache = EmbeddingCache(max_size=cache_size)
        
        # Определение размерности эмбеддингов
        self.embedding_dimensions = embedding_dimensions or self._detect_dimensions()
        
        # Инициализация ChromaDB
        self.chroma_client = chromadb.PersistentClient(path=persist_directory)
        self.collection = self.chroma_client.get_or_create_collection(
            name="1c_code_metadata",
            metadata={"hnsw:space": "cosine"}
        )
        
        # BM25 индекс (будет построен при добавлении документов)
        self.bm25_index = None
        self.bm25_documents = []
        
    def _detect_dimensions(self) -> int:
        """Определяет размерность эмбеддингов модели."""
        try:
            test_embedding = self._get_embedding("test")
            return len(test_embedding)
        except Exception:
            # Значения по умолчанию для популярных моделей
            defaults = {
                "Qwen3-Embedding-4B": 2560,
                "Qwen3-Embedding-8B": 4096,
                "text-embedding-3-small": 1536,
                "text-embedding-3-large": 3072,
            }
            for model_prefix, dims in defaults.items():
                if model_prefix.lower() in self.model.lower():
                    return dims
            return 1536  # По умолчанию
    
    @lru_cache(maxsize=256)
    def _get_embedding(self, text: str) -> List[float]:
        """Получает эмбеддинг для текста с кэшированием."""
        # Проверяем кэш
        cached = self.embedding_cache.get(text)
        if cached:
            return cached
        
        # Запрашиваем эмбеддинг
        response = self.client.embeddings.create(
            model=self.model,
            input=text
        )
        
        embedding = response.data[0].embedding
        
        # Сохраняем в кэш
        self.embedding_cache.put(text, embedding)
        
        return embedding
    
    def add_chunks(self, chunks: List[Chunk]):
        """Добавляет чанки в индекс."""
        if not chunks:
            return
        
        # Подготовка данных для ChromaDB
        ids = []
        documents = []
        metadatas = []
        embeddings = []
        
        for i, chunk in enumerate(chunks):
            chunk_id = f"{chunk.file_path}_{chunk.start_line}_{i}"
            
            # Формируем документ для поиска
            doc_text = f"{chunk.context}\n{chunk.content}"
            
            # Метаданные
            metadata = {
                "file_path": chunk.file_path,
                "object_type": chunk.object_type,
                "object_name": chunk.object_name,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
                "is_metadata": chunk.metadata.get('is_metadata', False),
                "source": chunk.metadata.get('source', 'base')
            }
            
            # Получаем эмбеддинг
            try:
                embedding = self._get_embedding(doc_text)
                
                ids.append(chunk_id)
                documents.append(doc_text)
                metadatas.append(metadata)
                embeddings.append(embedding)
                
            except Exception as e:
                print(f"Ошибка получения эмбеддинга для {chunk.file_path}: {e}")
        
        # Добавляем в ChromaDB порциями
        batch_size = 100
        for i in range(0, len(ids), batch_size):
            end_idx = min(i + batch_size, len(ids))
            
            self.collection.add(
                ids=ids[i:end_idx],
                documents=documents[i:end_idx],
                metadatas=metadatas[i:end_idx],
                embeddings=embeddings[i:end_idx]
            )
        
        # Обновляем BM25 индекс
        self._update_bm25_index(documents)
    
    def _update_bm25_index(self, new_documents: List[str]):
        """Обновляет BM25 индекс."""
        try:
            from rank_bm25 import BM25Okapi
            
            # Токенизация для BM25 (простая - по словам)
            tokenized_docs = [doc.lower().split() for doc in new_documents]
            
            if self.bm25_index is None:
                self.bm25_index = BM25Okapi(tokenized_docs)
                self.bm25_documents = new_documents
            else:
                # Пересоздаем индекс с новыми документами
                all_docs = self.bm25_documents + new_documents
                all_tokenized = [doc.lower().split() for doc in all_docs]
                self.bm25_index = BM25Okapi(all_tokenized)
                self.bm25_documents = all_docs
                
        except ImportError:
            print("rank-bm25 не установлен, BM25 поиск будет недоступен")
    
    def search(
        self,
        query: str,
        top_k: int = 10,
        enable_reranker: bool = False,
        min_score_threshold: float = 0.15,
        context_expansion: str = "siblings"
    ) -> List[Dict]:
        """Выполняет гибридный поиск."""
        
        # Векторный поиск через ChromaDB
        query_embedding = self._get_embedding(query)
        
        vector_results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k * 2,  # Берем больше кандидатов для реранкинга
            include=["documents", "metadatas", "distances"]
        )
        
        # Преобразуем результаты
        candidates = []
        if vector_results['documents'] and vector_results['documents'][0]:
            for i, doc in enumerate(vector_results['documents'][0]):
                distance = vector_results['distances'][0][i]
                # Конвертируем дистанцию в схожесть (cosine similarity)
                similarity = 1 - distance
                
                if similarity >= min_score_threshold:
                    candidates.append({
                        'content': doc,
                        'metadata': vector_results['metadatas'][0][i],
                        'vector_score': similarity,
                        'bm25_score': 0.0
                    })
        
        # BM25 поиск
        if self.bm25_index and candidates:
            query_tokens = query.lower().split()
            bm25_scores = self.bm25_index.get_scores(query_tokens)
            
            # Нормализуем BM25 scores
            max_bm25 = max(bm25_scores) if bm25_scores.any() else 1.0
            if max_bm25 > 0:
                bm25_scores = bm25_scores / max_bm25
            
            # Сопоставляем BM25 scores с кандидатами
            for candidate in candidates:
                doc_idx = self.bm25_documents.index(candidate['content']) \
                    if candidate['content'] in self.bm25_documents else -1
                
                if doc_idx >= 0:
                    candidate['bm25_score'] = float(bm25_scores[doc_idx])
        
        # Гибридный скоринг
        for candidate in candidates:
            candidate['hybrid_score'] = (
                self.bm25_alpha * candidate['bm25_score'] +
                (1 - self.bm25_alpha) * candidate['vector_score']
            )
        
        # Сортировка по гибридному скору
        candidates.sort(key=lambda x: x['hybrid_score'], reverse=True)
        
        # Применяем контекстное расширение
        if context_expansion == "siblings":
            candidates = self._expand_context_siblings(candidates, top_k)
        
        # Возвращаем топ-K результатов
        return candidates[:top_k]
    
    def _expand_context_siblings(self, results: List[Dict], top_k: int) -> List[Dict]:
        """Расширяет контекст за счет соседних чанков из того же файла."""
        if not results:
            return results
        
        expanded = []
        seen_ids = set()
        
        for result in results:
            if len(expanded) >= top_k:
                break
            
            metadata = result['metadata']
            file_path = metadata.get('file_path', '')
            object_name = metadata.get('object_name', '')
            
            # Ищем соседние чанки из того же объекта
            if file_path and object_name:
                sibling_results = self.collection.query(
                    where={
                        "$and": [
                            {"file_path": {"$eq": file_path}},
                            {"object_name": {"$eq": object_name}}
                        ]
                    },
                    n_results=3
                )
                
                if sibling_results['documents'] and sibling_results['documents'][0]:
                    for i, doc in enumerate(sibling_results['documents'][0]):
                        if doc not in seen_ids:
                            seen_ids.add(doc)
                            expanded_result = result.copy()
                            expanded_result['content'] = doc
                            expanded_result['metadata'] = sibling_results['metadatas'][0][i]
                            expanded_result['is_sibling'] = True
                            expanded.append(expanded_result)
            
            if result['content'] not in seen_ids:
                seen_ids.add(result['content'])
                expanded.append(result)
        
        return expanded
    
    def get_stats(self) -> Dict:
        """Возвращает статистику индекса."""
        return {
            "total_documents": self.collection.count(),
            "embedding_model": self.model,
            "embedding_dimensions": self.embedding_dimensions,
            "bm25_documents": len(self.bm25_documents),
            "cache_size": len(self.embedding_cache.cache)
        }
    
    def reset(self):
        """Сбрасывает индекс."""
        self.chroma_client.delete_collection(name="1c_code_metadata")
        self.collection = self.chroma_client.get_or_create_collection(
            name="1c_code_metadata",
            metadata={"hnsw:space": "cosine"}
        )
        self.bm25_index = None
        self.bm25_documents = []
