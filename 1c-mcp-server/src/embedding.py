"""
Модуль для работы с embedding-моделями через OpenAI-compatible API
"""
import asyncio
from typing import List, Optional
from functools import lru_cache
from collections import OrderedDict
import numpy as np
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings


class EmbeddingCache:
    """LRU-кэш для эмбеддингов"""
    
    def __init__(self, max_size: int = 256):
        self.max_size = max_size
        self.cache = OrderedDict()
    
    def get(self, key: str) -> Optional[List[float]]:
        if key in self.cache:
            # Переместить в конец (самый свежий)
            self.cache.move_to_end(key)
            return self.cache[key]
        return None
    
    def put(self, key: str, value: List[float]):
        if key in self.cache:
            self.cache.move_to_end(key)
        else:
            if len(self.cache) >= self.max_size:
                # Удалить самый старый элемент
                self.cache.popitem(last=False)
            self.cache[key] = value
    
    def clear(self):
        self.cache.clear()


class EmbeddingService:
    """Сервис для получения эмбеддингов"""
    
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url=settings.openai_api_base,
            api_key=settings.openai_api_key
        )
        self.model = settings.openai_model
        self.cache = EmbeddingCache(max_size=settings.embedding_cache_size)
        self._dimensions = settings.embedding_dimensions
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def get_embedding(self, text: str) -> List[float]:
        """Получить эмбеддинг для текста"""
        # Проверка кэша
        cached = self.cache.get(text)
        if cached is not None:
            return cached
        
        try:
            # Запрос к API
            kwargs = {"model": self.model, "input": text}
            if self._dimensions:
                kwargs["dimensions"] = self._dimensions
            
            response = await self.client.embeddings.create(**kwargs)
            embedding = response.data[0].embedding
            
            # Сохранение в кэш
            self.cache.put(text, embedding)
            
            return embedding
        except Exception as e:
            raise RuntimeError(f"Ошибка получения эмбеддинга: {e}")
    
    async def get_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Получить эмбеддинги для пакета текстов"""
        embeddings = []
        
        # Разделить на кэшированные и новые
        uncached_texts = []
        uncached_indices = []
        
        for i, text in enumerate(texts):
            cached = self.cache.get(text)
            if cached is not None:
                embeddings.append(cached)
            else:
                uncached_texts.append(text)
                uncached_indices.append(i)
        
        # Если все в кэше, вернуть
        if not uncached_texts:
            return embeddings
        
        # Заполнить места для новых эмбеддингов
        for _ in uncached_texts:
            embeddings.append(None)
        
        # Получить новые эмбеддинги
        try:
            kwargs = {"model": self.model, "input": uncached_texts}
            if self._dimensions:
                kwargs["dimensions"] = self._dimensions
            
            response = await self.client.embeddings.create(**kwargs)
            
            for i, emb_data in enumerate(response.data):
                embedding = emb_data.embedding
                text = uncached_texts[i]
                
                # Сохранить в кэш
                self.cache.put(text, embedding)
                
                # Вставить в правильный индекс
                original_idx = uncached_indices[i]
                embeddings[original_idx] = embedding
            
            return embeddings
        except Exception as e:
            raise RuntimeError(f"Ошибка получения пакета эмбеддингов: {e}")
    
    def clear_cache(self):
        """Очистить кэш эмбеддингов"""
        self.cache.clear()


# Глобальный экземпляр сервиса
embedding_service = EmbeddingService()
