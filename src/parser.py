"""
Парсер отчета по конфигурации 1С и файлов исходного кода.
Поддерживает основную конфигурацию и расширения.
"""
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import chardet


class ConfigMetadataParser:
    """Парсер для отчетов по конфигурации 1С."""
    
    def __init__(self, report_path: str):
        self.report_path = Path(report_path)
        self.metadata = {}
        self.objects = []
        
    def detect_encoding(self, file_path: Path) -> str:
        """Определяет кодировку файла."""
        with open(file_path, 'rb') as f:
            raw_data = f.read(10000)
            result = chardet.detect(raw_data)
            return result['encoding'] or 'utf-8'
    
    def parse_report(self) -> Dict:
        """Парсит отчет по конфигурации."""
        if not self.report_path.exists():
            raise FileNotFoundError(f"Отчет не найден: {self.report_path}")
        
        encoding = self.detect_encoding(self.report_path)
        
        with open(self.report_path, 'r', encoding=encoding, errors='ignore') as f:
            content = f.read()
        
        # Разбираем структуру отчета
        lines = content.split('\n')
        current_object = None
        current_section = None
        
        for line in lines:
            line = line.rstrip()
            
            # Определяем объекты метаданных
            obj_match = re.match(r'^(\d+)\s+([А-Яа-яA-Za-z]+)\s+"([^"]+)"', line)
            if obj_match:
                level, obj_type, obj_name = obj_match.groups()
                current_object = {
                    'type': obj_type,
                    'name': obj_name,
                    'level': int(level),
                    'attributes': [],
                    'modules': [],
                    'full_name': f"{obj_type}.{obj_name}"
                }
                self.objects.append(current_object)
                continue
            
            # Определяем атрибуты/реквизиты
            attr_match = re.match(r'^\s+(\d+)\s+Реквизит\s+"([^"]+)"\s+\(([^)]+)\)', line)
            if attr_match and current_object:
                level, attr_name, attr_type = attr_match.groups()
                current_object['attributes'].append({
                    'name': attr_name,
                    'type': attr_type,
                    'full_name': f"{current_object['full_name']}.{attr_name}"
                })
                continue
            
            # Определяем модули
            module_match = re.match(r'^\s+(\d+)\s+Модуль\s+"([^"]+)"', line)
            if module_match and current_object:
                level, module_name = module_match.groups()
                current_object['modules'].append(module_name)
                continue
        
        return {
            'objects': self.objects,
            'total_count': len(self.objects)
        }
    
    def get_object_hierarchy(self) -> Dict[str, List]:
        """Возвращает иерархию объектов."""
        hierarchy = {}
        for obj in self.objects:
            obj_type = obj['type']
            if obj_type not in hierarchy:
                hierarchy[obj_type] = []
            hierarchy[obj_type].append(obj)
        return hierarchy


class CodeFileLoader:
    """Загрузчик файлов исходного кода 1С."""
    
    def __init__(self, code_path: str):
        self.code_path = Path(code_path)
        self.files = []
        
    def detect_encoding(self, file_path: Path) -> str:
        """Определяет кодировку файла."""
        with open(file_path, 'rb') as f:
            raw_data = f.read(10000)
            result = chardet.detect(raw_data)
            return result['encoding'] or 'utf-8'
    
    def load_all_files(self) -> List[Dict]:
        """Загружает все файлы кода."""
        if not self.code_path.exists():
            raise FileNotFoundError(f"Папка с кодом не найдена: {self.code_path}")
        
        supported_extensions = ['.bsl', '.txt', '.xml']
        
        for root, dirs, files in os.walk(self.code_path):
            # Пропускаем служебные папки
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            
            for file in files:
                file_path = Path(root) / file
                if file_path.suffix.lower() in supported_extensions:
                    try:
                        encoding = self.detect_encoding(file_path)
                        with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
                            content = f.read()
                        
                        # Определяем относительный путь
                        rel_path = file_path.relative_to(self.code_path)
                        
                        self.files.append({
                            'path': str(rel_path),
                            'full_path': str(file_path),
                            'content': content,
                            'size': len(content),
                            'type': self._detect_file_type(str(rel_path))
                        })
                    except Exception as e:
                        print(f"Ошибка чтения файла {file_path}: {e}")
        
        return self.files
    
    def _detect_file_type(self, rel_path: str) -> str:
        """Определяет тип файла по пути."""
        path_parts = rel_path.split(os.sep)
        if len(path_parts) > 0:
            return path_parts[0]  # Catalogs, Documents, CommonModules и т.д.
        return 'unknown'


class ExtensionMerger:
    """Объединяет основную конфигурацию и расширения."""
    
    def __init__(self):
        self.base_metadata = {}
        self.extension_metadata = []
        self.merged_objects = {}
        
    def add_base_config(self, metadata: Dict, files: List[Dict]):
        """Добавляет основную конфигурацию."""
        self.base_metadata = metadata
        for obj in metadata.get('objects', []):
            key = obj['full_name']
            self.merged_objects[key] = {
                **obj,
                'files': [f for f in files if self._file_belongs_to_object(f, obj)],
                'extensions': []
            }
    
    def add_extension(self, name: str, metadata: Dict, files: List[Dict]):
        """Добавляет расширение."""
        ext_data = {
            'name': name,
            'metadata': metadata,
            'files': files
        }
        self.extension_metadata.append(ext_data)
        
        # Объединяем объекты
        for obj in metadata.get('objects', []):
            key = obj['full_name']
            if key in self.merged_objects:
                # Добавляем информацию из расширения
                base_obj = self.merged_objects[key]
                base_obj['extensions'].append({
                    'name': name,
                    'attributes': obj.get('attributes', []),
                    'files': [f for f in files if self._file_belongs_to_object(f, obj)]
                })
                
                # Объединяем атрибуты
                existing_attrs = {a['name'] for a in base_obj.get('attributes', [])}
                for attr in obj.get('attributes', []):
                    if attr['name'] not in existing_attrs:
                        base_obj.setdefault('attributes', []).append(attr)
            else:
                # Новый объект из расширения
                self.merged_objects[key] = {
                    **obj,
                    'files': [f for f in files if self._file_belongs_to_object(f, obj)],
                    'extensions': [{'name': name, 'attributes': obj.get('attributes', []), 'files': []}]
                }
    
    def _file_belongs_to_object(self, file: Dict, obj: Dict) -> bool:
        """Проверяет, принадлежит ли файл объекту."""
        obj_type = obj['type']
        obj_name = obj['name']
        path = file['path']
        
        # Проверяем соответствие пути типу объекта
        type_mapping = {
            'Catalog': 'Catalogs',
            'Document': 'Documents',
            'CommonModule': 'CommonModules',
            'DataProcessor': 'DataProcessors',
            'Report': 'Reports',
            'ChartOfAccounts': 'ChartsOfAccounts',
            'ChartOfCharacteristicTypes': 'ChartsOfCharacteristicTypes',
            'InformationRegister': 'InformationRegisters',
            'AccumulationRegister': 'AccumulationRegisters',
        }
        
        expected_folder = type_mapping.get(obj_type, obj_type + 's')
        return path.startswith(expected_folder + os.sep) and obj_name.replace(' ', '_') in path
    
    def get_merged_metadata(self) -> Dict:
        """Возвращает объединенные метаданные."""
        return {
            'objects': list(self.merged_objects.values()),
            'total_count': len(self.merged_objects),
            'extensions_count': len(self.extension_metadata)
        }
    
    def get_all_files(self) -> List[Dict]:
        """Возвращает все файлы с учетом расширений."""
        all_files = []
        seen_paths = set()
        
        # Файлы базовой конфигурации
        for obj_data in self.merged_objects.values():
            for file in obj_data.get('files', []):
                if file['path'] not in seen_paths:
                    all_files.append(file)
                    seen_paths.add(file['path'])
        
        # Файлы расширений
        for ext in self.extension_metadata:
            for file in ext['files']:
                if file['path'] not in seen_paths:
                    # Помечаем как файл расширения
                    file_with_ext = {**file, 'extension': ext['name']}
                    all_files.append(file_with_ext)
                    seen_paths.add(file['path'])
        
        return all_files
