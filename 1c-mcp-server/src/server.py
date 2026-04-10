"""
MCP сервер для поиска по коду и метаданным 1С
"""
import asyncio
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import settings
from .indexer import indexer


app = FastAPI(
    title="1C Code Metadata Search MCP Server",
    description="MCP-сервер для семантического поиска по коду и метаданным конфигураций 1С",
    version="1.0.0"
)


# Модели запросов/ответов
class SearchRequest(BaseModel):
    query: str = Field(..., description="Поисковый запрос")
    limit: int = Field(default=5, ge=1, le=20, description="Максимальное количество результатов")
    filter: Optional[Dict[str, Any]] = Field(default=None, description="Фильтр по метаданным")


class SearchResult(BaseModel):
    content: str
    metadata: Dict[str, Any]
    score: float
    distance: float


class SearchResponse(BaseModel):
    results: List[SearchResult]
    total: int


class IndexRequest(BaseModel):
    index_code: bool = Field(default=True, description="Индексировать код")
    index_metadata: bool = Field(default=True, description="Индексировать метаданные")


class IndexResponse(BaseModel):
    status: str
    message: str


# Эндпоинты
@app.get("/")
async def root():
    """Информация о сервере"""
    return {
        "name": "1C Code Metadata Search MCP Server",
        "version": "1.0.0",
        "description": "Сервер для семантического поиска по коду и метаданным 1С"
    }


@app.get("/health")
async def health_check():
    """Проверка здоровья сервера"""
    return {"status": "healthy"}


@app.post("/search/code", response_model=SearchResponse)
async def search_code(request: SearchRequest):
    """
    Семантический поиск по коду 1С
    
    - **query**: Поисковый запрос (естественный язык)
    - **limit**: Максимальное количество результатов (1-20)
    - **filter**: Опциональный фильтр по метаданным
    """
    try:
        results = await indexer.search_code(
            query=request.query,
            limit=request.limit,
            filter_dict=request.filter
        )
        
        formatted_results = [
            SearchResult(
                content=r['content'],
                metadata=r['metadata'],
                score=r['score'],
                distance=r['distance']
            )
            for r in results
        ]
        
        return SearchResponse(
            results=formatted_results,
            total=len(formatted_results)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/search/metadata", response_model=SearchResponse)
async def search_metadata(request: SearchRequest):
    """
    Семантический поиск по метаданным 1С
    
    - **query**: Поисковый запрос (естественный язык)
    - **limit**: Максимальное количество результатов (1-20)
    - **filter**: Опциональный фильтр по метаданным
    """
    try:
        results = await indexer.search_metadata(
            query=request.query,
            limit=request.limit,
            filter_dict=request.filter
        )
        
        formatted_results = [
            SearchResult(
                content=r['content'],
                metadata=r['metadata'],
                score=r['score'],
                distance=r['distance']
            )
            for r in results
        ]
        
        return SearchResponse(
            results=formatted_results,
            total=len(formatted_results)
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/index", response_model=IndexResponse)
async def start_indexing(request: IndexRequest = None):
    """
    Запустить индексацию кода и/или метаданных
    
    - **index_code**: Индексировать код (по умолчанию True)
    - **index_metadata**: Индексировать метаданные (по умолчанию True)
    """
    if request is None:
        request = IndexRequest()
    
    try:
        tasks = []
        
        if request.index_code:
            tasks.append(indexer.index_code_files())
        
        if request.index_metadata:
            tasks.append(indexer.index_metadata_file())
        
        if tasks:
            await asyncio.gather(*tasks)
        
        return IndexResponse(
            status="success",
            message="Индексация завершена"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка индексации: {str(e)}")


@app.get("/collections/stats")
async def get_collection_stats():
    """Получить статистику по коллекциям"""
    stats = {}
    
    if indexer.code_collection:
        try:
            count = indexer.code_collection.count()
            stats["code"] = {"count": count}
        except Exception:
            stats["code"] = {"count": 0}
    
    if indexer.metadata_collection:
        try:
            count = indexer.metadata_collection.count()
            stats["metadata"] = {"count": count}
        except Exception:
            stats["metadata"] = {"count": 0}
    
    return stats


# MCP-specific endpoints (для совместимости с MCP протоколом)
@app.get("/mcp/tools")
async def list_tools():
    """Список доступных MCP инструментов"""
    return {
        "tools": [
            {
                "name": "search_code",
                "description": "Семантический поиск по коду 1С",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Поисковый запрос"},
                        "limit": {"type": "integer", "default": 5, "description": "Количество результатов"}
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "search_metadata",
                "description": "Семантический поиск по метаданным 1С",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Поисковый запрос"},
                        "limit": {"type": "integer", "default": 5, "description": "Количество результатов"}
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "index_data",
                "description": "Запустить индексацию данных",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "index_code": {"type": "boolean", "default": True},
                        "index_metadata": {"type": "boolean", "default": True}
                    }
                }
            }
        ]
    }


@app.post("/mcp/tools/call")
async def call_tool(tool_call: Dict[str, Any]):
    """Вызов MCP инструмента"""
    tool_name = tool_call.get("name")
    arguments = tool_call.get("arguments", {})
    
    if tool_name == "search_code":
        request = SearchRequest(
            query=arguments.get("query", ""),
            limit=arguments.get("limit", 5),
            filter=arguments.get("filter")
        )
        return await search_code(request)
    
    elif tool_name == "search_metadata":
        request = SearchRequest(
            query=arguments.get("query", ""),
            limit=arguments.get("limit", 5),
            filter=arguments.get("filter")
        )
        return await search_metadata(request)
    
    elif tool_name == "index_data":
        request = IndexRequest(
            index_code=arguments.get("index_code", True),
            index_metadata=arguments.get("index_metadata", True)
        )
        return await start_indexing(request)
    
    else:
        raise HTTPException(status_code=404, detail=f"Инструмент '{tool_name}' не найден")
