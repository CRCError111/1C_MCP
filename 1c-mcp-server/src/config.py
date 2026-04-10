"""
Конфигурация MCP сервера для поиска по коду и метаданным 1С
"""
import os
from typing import Optional, Literal
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Настройки сервера"""
    
    # Обязательные параметры
    license_key: str = Field(..., env="LICENSE_KEY", description="Лицензионный ключ")
    metadata_path: str = Field(..., env="METADATA_PATH", description="Путь к отчету по метаданным")
    code_path: str = Field(..., env="CODE_PATH", description="Путь к файлам кода")
    
    # Параметры подключения к API эмбеддингов
    openai_api_base: str = Field(
        default="http://localhost:1234/v1",
        env="OPENAI_API_BASE",
        description="URL API для эмбеддингов"
    )
    openai_api_key: str = Field(
        default="lm-studio",
        env="OPENAI_API_KEY",
        description="API ключ для эмбеддингов"
    )
    openai_model: str = Field(
        default="Qwen3-Embedding-4B",
        env="OPENAI_MODEL",
        description="Модель для эмбеддингов"
    )
    
    # Параметры индексации
    reset_database: bool = Field(
        default=False,
        env="RESET_DATABASE",
        description="Сбросить базу данных при запуске"
    )
    index_code: bool = Field(
        default=True,
        env="INDEX_CODE",
        description="Индексировать код"
    )
    index_metadata: bool = Field(
        default=True,
        env="INDEX_METADATA",
        description="Индексировать метаданные"
    )
    index_help: bool = Field(
        default=True,
        env="INDEX_HELP",
        description="Индексировать справку"
    )
    index_forms_semantic: bool = Field(
        default=True,
        env="INDEX_FORMS_SEMANTIC",
        description="Семантическая индексация форм"
    )
    index_batch_size: int = Field(
        default=25,
        env="INDEX_BATCH_SIZE",
        ge=1,
        le=100,
        description="Размер пакета при индексации"
    )
    chunk_size: int = Field(
        default=1000,
        env="CHUNK_SIZE",
        ge=100,
        le=5000,
        description="Размер чанка (в токенах/символах)"
    )
    chunk_overlap: int = Field(
        default=100,
        env="CHUNK_OVERLAP",
        ge=0,
        le=500,
        description="Перекрытие чанков (общее)"
    )
    chunk_overlap_code: int = Field(
        default=100,
        env="CHUNK_OVERLAP_CODE",
        ge=0,
        le=500,
        description="Перекрытие для BSL-кода"
    )
    chunk_overlap_text: int = Field(
        default=200,
        env="CHUNK_OVERLAP_TEXT",
        ge=0,
        le=500,
        description="Перекрытие для метаданных/XML"
    )
    
    # Параметры поиска
    enable_reranker: bool = Field(
        default=False,
        env="ENABLE_RERANKER",
        description="Включить реранкеринг"
    )
    bm25_alpha: float = Field(
        default=0.5,
        env="BM25_ALPHA",
        ge=0.0,
        le=1.0,
        description="Вес BM25 в гибридном поиске (0-1)"
    )
    context_expansion: Literal["siblings", "parent", "none"] = Field(
        default="siblings",
        env="CONTEXT_EXPANSION",
        description="Стратегия расширения контекста"
    )
    min_score_threshold: float = Field(
        default=0.15,
        env="MIN_SCORE_THRESHOLD",
        ge=0.0,
        le=1.0,
        description="Минимальный порог scores (0-1)"
    )
    reranker_top_k: int = Field(
        default=20,
        env="RERANKER_TOP_K",
        ge=1,
        le=100,
        description="Количество кандидатов для реранкера"
    )
    embedding_cache_size: int = Field(
        default=256,
        env="EMBEDDING_CACHE_SIZE",
        ge=0,
        le=10000,
        description="Размер LRU-кэша эмбеддингов"
    )
    embedding_dimensions: Optional[int] = Field(
        default=None,
        env="EMBEDDING_DIMENSIONS",
        description="Размерность эмбеддингов (если поддерживается)"
    )
    
    # Пути к данным
    chroma_db_path: str = Field(
        default="./chroma_db",
        env="CHROMA_DB_PATH",
        description="Путь к базе данных ChromaDB"
    )
    
    # Сервер
    host: str = Field(default="0.0.0.0", env="HOST", description="Хост сервера")
    port: int = Field(default=8000, env="PORT", ge=1, le=65535, description="Порт сервера")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Глобальный экземпляр настроек
settings = Settings()
