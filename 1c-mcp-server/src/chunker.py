"""
Модуль для чанкинга (разбиения на части) кода и метаданных 1С
"""
import re
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass


@dataclass
class Chunk:
    """Представляет чанк текста с метаданными"""
    content: str
    metadata: Dict[str, Any]
    start_line: int = 0
    end_line: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "metadata": self.metadata,
            "start_line": self.start_line,
            "end_line": self.end_line
        }


class BSLChunker:
    """Чанкер для BSL-кода 1С"""
    
    def __init__(self, chunk_size: int = 1000, overlap: int = 100):
        self.chunk_size = chunk_size
        self.overlap = overlap
        
        # Паттерны для разбиения кода 1С
        self.proc_pattern = re.compile(
            r'^(Процедура|Функция)\s+(\w+)',
            re.MULTILINE | re.IGNORECASE
        )
        self.end_proc_pattern = re.compile(
            r'^(КонецПроцедуры|КонецФункции)',
            re.MULTILINE | re.IGNORECASE
        )
    
    def chunk_code(self, code: str, file_path: str) -> List[Chunk]:
        """Разбить код на чанки с учетом структуры процедур/функций"""
        chunks = []
        lines = code.split('\n')
        
        # Найти границы процедур/функций
        proc_boundaries = self._find_procedure_boundaries(lines)
        
        if not proc_boundaries:
            # Если не найдено процедур, разбивать по размеру
            return self._chunk_by_size(code, file_path)
        
        # Создать чанки на основе процедур
        for i, (start, end, proc_name) in enumerate(proc_boundaries):
            proc_code = '\n'.join(lines[start:end])
            
            chunk = Chunk(
                content=proc_code,
                metadata={
                    "file_path": file_path,
                    "type": "procedure",
                    "name": proc_name,
                    "line_start": start + 1,
                    "line_end": end + 1
                },
                start_line=start + 1,
                end_line=end + 1
            )
            chunks.append(chunk)
        
        # Обработать код между процедурами (если есть)
        if proc_boundaries[0][0] > 0:
            header_code = '\n'.join(lines[:proc_boundaries[0][0]])
            if header_code.strip():
                chunk = Chunk(
                    content=header_code,
                    metadata={
                        "file_path": file_path,
                        "type": "header",
                        "name": "module_header"
                    },
                    start_line=1,
                    end_line=proc_boundaries[0][0]
                )
                chunks.insert(0, chunk)
        
        return chunks
    
    def _find_procedure_boundaries(self, lines: List[str]) -> List[Tuple[int, int, str]]:
        """Найти границы всех процедур/функций"""
        boundaries = []
        current_start = None
        current_name = None
        
        for i, line in enumerate(lines):
            # Поиск начала процедуры
            match = self.proc_pattern.match(line.strip())
            if match:
                if current_start is not None:
                    # Завершить предыдущую процедуру
                    boundaries.append((current_start, i, current_name))
                current_start = i
                current_name = match.group(2)
            
            # Поиск конца процедуры
            elif self.end_proc_pattern.match(line.strip()):
                if current_start is not None:
                    boundaries.append((current_start, i + 1, current_name))
                    current_start = None
                    current_name = None
        
        # Завершить последнюю процедуру
        if current_start is not None:
            boundaries.append((current_start, len(lines), current_name))
        
        return boundaries
    
    def _chunk_by_size(self, code: str, file_path: str) -> List[Chunk]:
        """Разбить код по размеру с перекрытием"""
        chunks = []
        lines = code.split('\n')
        
        i = 0
        while i < len(lines):
            chunk_lines = lines[i:i + self.chunk_size // 50]  # Примерно 50 символов на строку
            chunk_content = '\n'.join(chunk_lines)
            
            chunk = Chunk(
                content=chunk_content,
                metadata={
                    "file_path": file_path,
                    "type": "code_block",
                    "line_start": i + 1,
                    "line_end": i + len(chunk_lines)
                },
                start_line=i + 1,
                end_line=i + len(chunk_lines)
            )
            chunks.append(chunk)
            
            # Перемещение с перекрытием
            step = len(chunk_lines) - (self.overlap // 50)
            if step <= 0:
                step = 1
            i += step
        
        return chunks


class TextChunker:
    """Чанкер для текстовых данных (метаданные, справка)"""
    
    def __init__(self, chunk_size: int = 1000, overlap: int = 200):
        self.chunk_size = chunk_size
        self.overlap = overlap
    
    def chunk_text(self, text: str, metadata: Dict[str, Any]) -> List[Chunk]:
        """Разбить текст на чанки с перекрытием"""
        chunks = []
        
        # Разбить на абзацы/предложения
        paragraphs = text.split('\n\n')
        
        current_chunk = ""
        current_metadata = metadata.copy()
        start_pos = 0
        
        for para in paragraphs:
            if not para.strip():
                continue
            
            # Если добавление абзаца превышает размер чанка
            if len(current_chunk) + len(para) > self.chunk_size and current_chunk:
                # Сохранить текущий чанк
                chunk = Chunk(
                    content=current_chunk,
                    metadata=current_metadata,
                    start_line=start_pos,
                    end_line=start_pos + current_chunk.count('\n')
                )
                chunks.append(chunk)
                
                # Начать новый чанк с перекрытием
                overlap_text = current_chunk[-self.overlap:] if len(current_chunk) > self.overlap else ""
                current_chunk = overlap_text + "\n\n" + para
                start_pos = current_chunk.find(para)
            else:
                if not current_chunk:
                    start_pos = text.find(para)
                current_chunk += ("\n\n" if current_chunk else "") + para
        
        # Добавить последний чанк
        if current_chunk.strip():
            chunk = Chunk(
                content=current_chunk,
                metadata=current_metadata,
                start_line=start_pos,
                end_line=start_pos + current_chunk.count('\n')
            )
            chunks.append(chunk)
        
        return chunks


def create_chunker(file_type: str, chunk_size: int, overlap: int):
    """Фабрика для создания чанкеров"""
    if file_type in ['bsl', '1c']:
        return BSLChunker(chunk_size=chunk_size, overlap=overlap)
    else:
        return TextChunker(chunk_size=chunk_size, overlap=overlap)
