"""
OCR 缓存模块：基于文件 hash 的缓存，避免重复识别同一图片
支持多线程 OCR 处理和进度回调
"""
import hashlib
import json
import os
from pathlib import Path
from typing import List, Dict, Optional, Callable, Tuple
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from src.logger import get_logger

logger = get_logger(__name__)


@dataclass
class CacheEntry:
    """缓存条目"""
    file_hash: str
    file_path: str
    result_json: str  # JSON 序列化的 OCR 结果
    created_at: float  # 创建时间戳


class OCRCache:
    """OCR 结果缓存"""

    def __init__(self, cache_dir: Optional[str] = None):
        """
        初始化缓存

        Args:
            cache_dir: 缓存目录路径，默认使用项目根目录下的 .ocr_cache/
        """
        if cache_dir is None:
            cache_dir = Path(__file__).parent.parent / '.ocr_cache'
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_file = self.cache_dir / 'cache_index.json'
        self._lock = threading.Lock()
        self._cache_index: Dict[str, CacheEntry] = {}
        self._load_index()

    def _load_index(self):
        """加载缓存索引"""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for entry in data.values():
                        self._cache_index[entry['file_hash']] = CacheEntry(**entry)
                logger.info(f"Loaded {len(self._cache_index)} cache entries")
            except Exception as e:
                logger.warning(f"Failed to load cache index: {e}")
                self._cache_index = {}

    def _save_index(self):
        """保存缓存索引"""
        try:
            data = {k: asdict(v) for k, v in self._cache_index.items()}
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Failed to save cache index: {e}")

    @staticmethod
    def compute_file_hash(file_path: str) -> str:
        """
        计算文件的 MD5 hash

        Args:
            file_path: 文件路径

        Returns:
            str: MD5 hash 字符串
        """
        hash_md5 = hashlib.md5()
        with open(file_path, 'rb') as f:
            # 分块读取大文件
            for chunk in iter(lambda: f.read(8192), b''):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def get(self, file_path: str) -> Optional[str]:
        """
        获取缓存的 OCR 结果

        Args:
            file_path: 文件路径

        Returns:
            Optional[str]: JSON 序列化的 OCR 结果，如果未命中返回 None
        """
        file_hash = self.compute_file_hash(file_path)
        with self._lock:
            if file_hash in self._cache_index:
                entry = self._cache_index[file_hash]
                # 验证文件是否存在且未修改
                if os.path.exists(entry.file_path):
                    logger.debug(f"Cache hit for: {file_path}")
                    return entry.result_json
                else:
                    # 文件已删除，移除缓存条目
                    del self._cache_index[file_hash]
        return None

    def set(self, file_path: str, result_json: str):
        """
        保存 OCR 结果到缓存

        Args:
            file_path: 文件路径
            result_json: JSON 序列化的 OCR 结果
        """
        file_hash = self.compute_file_hash(file_path)
        entry = CacheEntry(
            file_hash=file_hash,
            file_path=file_path,
            result_json=result_json,
            created_at=os.path.getmtime(file_path)
        )
        with self._lock:
            self._cache_index[file_hash] = entry
            self._save_index()
        logger.debug(f"Cached result for: {file_path}")

    def invalidate(self, file_path: str):
        """
        使指定文件的缓存失效

        Args:
            file_path: 文件路径
        """
        file_hash = self.compute_file_hash(file_path)
        with self._lock:
            if file_hash in self._cache_index:
                del self._cache_index[file_hash]
                self._save_index()
                logger.debug(f"Cache invalidated for: {file_path}")

    def clear(self):
        """清空所有缓存"""
        with self._lock:
            self._cache_index.clear()
            self._save_index()
        logger.info("Cache cleared")

    def get_stats(self) -> Dict[str, int]:
        """获取缓存统计信息"""
        with self._lock:
            return {
                'entries': len(self._cache_index),
                'cache_size_mb': sum(
                    len(json.dumps(asdict(v))) for v in self._cache_index.values()
                ) / (1024 * 1024)
            }


def parallel_ocr_process(
    image_paths: List[str],
    ocr_engine,
    cache: Optional[OCRCache] = None,
    max_workers: int = 4,
    progress_callback: Optional[Callable[[int, int], None]] = None
) -> List[Tuple[str, any]]:
    """
    并行处理多张图片的 OCR 识别

    Args:
        image_paths: 图片路径列表
        ocr_engine: OCREngine 实例
        cache: OCRCache 实例（可选）
        max_workers: 最大线程数
        progress_callback: 进度回调函数 (completed, total)

    Returns:
        List[Tuple[str, any]]: [(图片路径, OCR结果), ...]
    """
    results = []
    total = len(image_paths)
    completed = 0
    lock = threading.Lock()

    def process_single(image_path: str) -> Tuple[str, any]:
        """处理单张图片"""
        nonlocal completed

        # 检查缓存
        if cache:
            cached = cache.get(image_path)
            if cached:
                import json as json_mod
                from src.ocr_engine import OCRResult
                data = json_mod.loads(cached)
                # 反序列化 OCRResult
                blocks = []
                for b in data.get('blocks', []):
                    from dataclasses import replace
                    from src.ocr_engine import TextBlock
                    blocks.append(TextBlock(**b))
                result = OCRResult(
                    blocks=blocks,
                    full_text=data.get('full_text', ''),
                    page_count=data.get('page_count', 1),
                    success=data.get('success', True),
                    error_message=data.get('error_message', '')
                )
                with lock:
                    completed += 1
                    if progress_callback:
                        progress_callback(completed, total)
                return image_path, result

        # 执行 OCR
        result = ocr_engine.recognize(image_path)

        # 保存到缓存
        if cache and result.success:
            import json as json_mod
            data = {
                'blocks': [
                    {'text': b.text, 'confidence': b.confidence, 'bbox': b.bbox, 'line_number': b.line_number}
                    for b in result.blocks
                ],
                'full_text': result.full_text,
                'page_count': result.page_count,
                'success': result.success,
                'error_message': result.error_message
            }
            cache.set(image_path, json_mod.dumps(data, ensure_ascii=False))

        with lock:
            completed += 1
            if progress_callback:
                progress_callback(completed, total)

        return image_path, result

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_single, path): path for path in image_paths}
        for future in as_completed(futures):
            try:
                path, result = future.result()
                results.append((path, result))
            except Exception as e:
                path = futures[future]
                logger.error(f"Failed to process {path}: {e}")
                from src.ocr_engine import OCRResult
                results.append((path, OCRResult(
                    blocks=[],
                    full_text="",
                    success=False,
                    error_message=str(e)
                )))

    # 按原始顺序排序
    path_to_result = dict(results)
    results = [(path, path_to_result[path]) for path in image_paths if path in path_to_result]

    return results


class BatchOCRProcessor:
    """批量 OCR 处理器"""

    def __init__(
        self,
        ocr_engine=None,
        cache_dir: Optional[str] = None,
        max_workers: int = 4
    ):
        """
        初始化批量处理器

        Args:
            ocr_engine: OCREngine 实例（可选，会在首次使用时创建）
            cache_dir: 缓存目录
            max_workers: 最大并发数
        """
        self._ocr_engine = ocr_engine
        self.cache = OCRCache(cache_dir) if cache_dir else None
        self.max_workers = max_workers

    @property
    def ocr_engine(self):
        """延迟初始化 OCR 引擎"""
        if self._ocr_engine is None:
            from src.ocr_engine import OCREngine
            self._ocr_engine = OCREngine()
        return self._ocr_engine

    def process_batch(
        self,
        image_paths: List[str],
        show_progress: bool = False,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> List[Tuple[str, any]]:
        """
        批量处理图片

        Args:
            image_paths: 图片路径列表
            show_progress: 是否显示进度
            progress_callback: 进度回调

        Returns:
            List[Tuple[str, OCRResult]]: 结果列表
        """
        if show_progress:
            from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
            from rich.console import Console

            console = Console()

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                console=console
            ) as progress:
                task = progress.add_task(
                    f"OCR 识别中 ({len(image_paths)} 张图片)...",
                    total=len(image_paths)
                )

                def update_progress(completed, total):
                    progress.update(task, completed=completed)

                return parallel_ocr_process(
                    image_paths,
                    self.ocr_engine,
                    cache=self.cache,
                    max_workers=self.max_workers,
                    progress_callback=update_progress if show_progress else None
                )
        else:
            return parallel_ocr_process(
                image_paths,
                self.ocr_engine,
                cache=self.cache,
                max_workers=self.max_workers,
                progress_callback=progress_callback
            )

    def process_directory(
        self,
        directory: str,
        extensions: List[str] = None,
        show_progress: bool = False
    ) -> List[Tuple[str, any]]:
        """
        处理目录下所有图片

        Args:
            directory: 目录路径
            extensions: 支持的扩展名列表
            show_progress: 是否显示进度

        Returns:
            List[Tuple[str, OCRResult]]: 结果列表
        """
        if extensions is None:
            extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.pdf']

        image_paths = []
        for ext in extensions:
            image_paths.extend(Path(directory).glob(f'*{ext}'))
            image_paths.extend(Path(directory).glob(f'*{ext.upper()}'))

        image_paths = [str(p) for p in image_paths]

        if not image_paths:
            logger.warning(f"No images found in {directory}")
            return []

        logger.info(f"Found {len(image_paths)} images in {directory}")

        return self.process_batch(image_paths, show_progress=show_progress)

    def get_cache_stats(self) -> Dict[str, int]:
        """获取缓存统计"""
        if self.cache:
            return self.cache.get_stats()
        return {'entries': 0, 'cache_size_mb': 0}

    def clear_cache(self):
        """清空缓存"""
        if self.cache:
            self.cache.clear()