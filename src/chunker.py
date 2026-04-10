"""
Чанкер для разбиения кода 1С на смысловые части.
Учитывает структуру BSL и метаданных.
"""
import re
from typing import List, Dict, Tuple
from dataclasses import dataclass


@dataclass
class Chunk:
    """Представляет один чанк кода."""
    content: str
    start_line: int
    end_line: int
    file_path: str
    object_type: str
    object_name: str
    context: str = ""
    metadata: Dict = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class BSLChunker:
    """Разбивает код 1С (BSL) на чанки."""
    
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 100):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        
        # Паттерны для определения границ процедур/функций
        self.proc_pattern = re.compile(
            r'^(?:Процедура|Функция|Procedure|Function)\s+(\w+)', 
            re.IGNORECASE | re.MULTILINE
        )
        
        # Паттерны для определения конца процедуры/функции
        self.end_proc_pattern = re.compile(
            r'^(?:КонецПроцедуры|КонецФункции|EndProcedure|EndFunction)', 
            re.IGNORECASE | re.MULTILINE
        )
        
        # Паттерны для комментариев
        self.comment_pattern = re.compile(r'^\s*//.*$')
        
        # Паттерны для директив компиляции
        self.directive_pattern = re.compile(r'^\s*&[А-Яа-яA-Za-z]+.*$')
    
    def chunk_file(self, file_data: Dict) -> List[Chunk]:
        """Разбивает файл на чанки."""
        content = file_data['content']
        file_path = file_data['path']
        
        # Определяем тип объекта и имя из пути
        object_type, object_name = self._extract_object_info(file_path)
        
        lines = content.split('\n')
        chunks = []
        
        # Стратегия 1: Разбиение по процедурам/функциям
        proc_chunks = self._split_by_procedures(lines, file_path, object_type, object_name)
        
        if proc_chunks:
            # Если удалось разбить по процедурам, объединяем маленькие
            chunks = self._merge_small_chunks(proc_chunks)
        else:
            # Стратегия 2: Посимвольное разбиение с учетом строк
            chunks = self._split_by_size(lines, file_path, object_type, object_name)
        
        # Добавляем контекст к каждому чанку
        for chunk in chunks:
            chunk.context = self._generate_context(chunk, object_type, object_name)
        
        return chunks
    
    def _extract_object_info(self, file_path: str) -> Tuple[str, str]:
        """Извлекает тип объекта и имя из пути."""
        parts = file_path.replace('\\', '/').split('/')
        
        if len(parts) < 2:
            return 'Unknown', 'Unknown'
        
        type_mapping = {
            'Catalogs': 'Catalog',
            'Documents': 'Document',
            'CommonModules': 'CommonModule',
            'DataProcessors': 'DataProcessor',
            'Reports': 'Report',
            'ChartsOfAccounts': 'ChartOfAccounts',
            'InformationRegisters': 'InformationRegister',
            'AccumulationRegisters': 'AccumulationRegister',
        }
        
        folder = parts[0]
        object_type = type_mapping.get(folder, folder.rstrip('s'))
        
        # Имя объекта - обычно следующая папка или имя файла
        if len(parts) > 2:
            object_name = parts[1].replace('_', ' ')
        else:
            object_name = parts[1].replace('.bsl', '').replace('.txt', '')
        
        return object_type, object_name
    
    def _split_by_procedures(self, lines: List[str], file_path: str, 
                            object_type: str, object_name: str) -> List[Chunk]:
        """Разбивает код по процедурам и функциям."""
        chunks = []
        current_proc_lines = []
        current_proc_start = 0
        in_proc = False
        
        for i, line in enumerate(lines):
            # Проверяем начало процедуры/функции
            if self.proc_pattern.match(line.strip()):
                if in_proc and current_proc_lines:
                    # Сохраняем предыдущую процедуру
                    chunk = Chunk(
                        content='\n'.join(current_proc_lines),
                        start_line=current_proc_start + 1,
                        end_line=i,
                        file_path=file_path,
                        object_type=object_type,
                        object_name=object_name
                    )
                    chunks.append(chunk)
                
                current_proc_lines = [line]
                current_proc_start = i
                in_proc = True
            
            elif in_proc:
                current_proc_lines.append(line)
                
                # Проверяем конец процедуры
                if self.end_proc_pattern.match(line.strip()):
                    chunk = Chunk(
                        content='\n'.join(current_proc_lines),
                        start_line=current_proc_start + 1,
                        end_line=i + 1,
                        file_path=file_path,
                        object_type=object_type,
                        object_name=object_name
                    )
                    chunks.append(chunk)
                    current_proc_lines = []
                    in_proc = False
        
        # Добавляем оставшийся код
        if current_proc_lines:
            chunk = Chunk(
                content='\n'.join(current_proc_lines),
                start_line=current_proc_start + 1,
                end_line=len(lines),
                file_path=file_path,
                object_type=object_type,
                object_name=object_name
            )
            chunks.append(chunk)
        
        return chunks
    
    def _split_by_size(self, lines: List[str], file_path: str, 
                      object_type: str, object_name: str) -> List[Chunk]:
        """Разбивает код по размеру с учетом перекрытия."""
        chunks = []
        current_lines = []
        current_size = 0
        start_line = 0
        
        for i, line in enumerate(lines):
            line_size = len(line) + 1  # +1 для символа новой строки
            
            if current_size + line_size > self.chunk_size and current_lines:
                # Создаем чанк
                chunk = Chunk(
                    content='\n'.join(current_lines),
                    start_line=start_line + 1,
                    end_line=i,
                    file_path=file_path,
                    object_type=object_type,
                    object_name=object_name
                )
                chunks.append(chunk)
                
                # Перекрываемся
                overlap_lines = []
                overlap_size = 0
                for prev_line in reversed(current_lines):
                    if overlap_size + len(prev_line) + 1 <= self.chunk_overlap:
                        overlap_lines.insert(0, prev_line)
                        overlap_size += len(prev_line) + 1
                    else:
                        break
                
                current_lines = overlap_lines
                current_size = overlap_size
                start_line = i - len(overlap_lines)
            
            current_lines.append(line)
            current_size += line_size
        
        # Добавляем последний чанк
        if current_lines:
            chunk = Chunk(
                content='\n'.join(current_lines),
                start_line=start_line + 1,
                end_line=len(lines),
                file_path=file_path,
                object_type=object_type,
                object_name=object_name
            )
            chunks.append(chunk)
        
        return chunks
    
    def _merge_small_chunks(self, chunks: List[Chunk], min_size: int = 200) -> List[Chunk]:
        """Объединяет маленькие чанки."""
        if not chunks:
            return chunks
        
        merged = []
        current_chunk = chunks[0]
        
        for next_chunk in chunks[1:]:
            combined_size = len(current_chunk.content) + len(next_chunk.content)
            
            if combined_size <= self.chunk_size and len(current_chunk.content) < min_size:
                # Объединяем
                current_chunk = Chunk(
                    content=current_chunk.content + '\n\n' + next_chunk.content,
                    start_line=current_chunk.start_line,
                    end_line=next_chunk.end_line,
                    file_path=current_chunk.file_path,
                    object_type=current_chunk.object_type,
                    object_name=current_chunk.object_name
                )
            else:
                merged.append(current_chunk)
                current_chunk = next_chunk
        
        merged.append(current_chunk)
        return merged
    
    def _generate_context(self, chunk: Chunk, object_type: str, object_name: str) -> str:
        """Генерирует контекст для чанка."""
        context_parts = [
            f"Объект 1С: {object_type} '{object_name}'",
            f"Файл: {chunk.file_path}",
            f"Строки: {chunk.start_line}-{chunk.end_line}"
        ]
        
        # Добавляем информацию о расширении если есть
        if chunk.metadata.get('extension'):
            context_parts.append(f"Расширение: {chunk.metadata['extension']}")
        
        return ' | '.join(context_parts)


class MetadataChunker:
    """Разбивает метаданные (отчет по конфигурации) на чанки."""
    
    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def chunk_metadata(self, metadata: Dict, source: str = "base") -> List[Chunk]:
        """Разбивает метаданные на чанки."""
        chunks = []
        
        objects = metadata.get('objects', [])
        
        # Группируем объекты по типам
        by_type = {}
        for obj in objects:
            obj_type = obj['type']
            if obj_type not in by_type:
                by_type[obj_type] = []
            by_type[obj_type].append(obj)
        
        # Создаем чанки для каждого типа
        for obj_type, type_objects in by_type.items():
            # Чанк с описанием типа
            type_desc = f"Тип метаданных: {obj_type}\nКоличество объектов: {len(type_objects)}\n\n"
            
            for obj in type_objects:
                obj_desc = self._format_object_description(obj, source)
                
                chunk = Chunk(
                    content=type_desc + obj_desc,
                    start_line=0,
                    end_line=0,
                    file_path=f"metadata/{obj_type}.txt",
                    object_type=obj_type,
                    object_name=obj['name'],
                    metadata={'source': source, 'is_metadata': True}
                )
                chunks.append(chunk)
        
        return chunks
    
    def _format_object_description(self, obj: Dict, source: str) -> str:
        """Форматирует описание объекта."""
        lines = [
            f"Объект: {obj['full_name']}",
        ]
        
        if obj.get('attributes'):
            lines.append("\nРеквизиты:")
            for attr in obj['attributes'][:20]:  # Ограничиваем количество
                lines.append(f"  - {attr['name']} ({attr['type']})")
            if len(obj['attributes']) > 20:
                lines.append(f"  ... и ещё {len(obj['attributes']) - 20}")
        
        if obj.get('modules'):
            lines.append("\nМодули:")
            for module in obj['modules']:
                lines.append(f"  - {module}")
        
        if obj.get('extensions'):
            lines.append("\nРасширения:")
            for ext in obj['extensions']:
                lines.append(f"  - {ext['name']}")
                if ext.get('attributes'):
                    for attr in ext['attributes'][:5]:
                        lines.append(f"    • Доп. реквизит: {attr['name']} ({attr['type']})")
        
        return '\n'.join(lines)
