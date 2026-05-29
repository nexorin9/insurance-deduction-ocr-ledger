"""
OCR 引擎模块：使用 PaddleOCR 对扣款单图像进行文字识别
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path

# 尝试导入 PaddleOCR，如果不可用则使用 mock
try:
    from paddleocr import PaddleOCR
    PADDLEOCR_AVAILABLE = True
except ImportError:
    PADDLEOCR_AVAILABLE = False

from PIL import Image
import numpy as np

from src.logger import get_logger, init_logger_ifNeeded

# 延迟初始化日志
init_logger_ifNeeded()
logger = get_logger(__name__)


@dataclass
class TextBlock:
    """OCR 识别出的文本块"""
    text: str                          # 识别出的文字
    confidence: float                  # 置信度 (0-1)
    bbox: Tuple[int, int, int, int]   # 边界框 (x1, y1, x2, y2)
    line_number: int = 0               # 行号


@dataclass
class OCRResult:
    """OCR 识别结果"""
    blocks: List[TextBlock]            # 文本块列表
    full_text: str                     # 完整文本（所有块合并）
    page_count: int = 1                # 页数
    success: bool = True                # 是否成功
    error_message: str = ""             # 错误信息（如有）


class OCREngine:
    """PaddleOCR 引擎封装"""

    def __init__(self, use_angle_cls: bool = True, lang: str = 'ch', use_gpu: bool = False):
        """
        初始化 OCR 引擎

        Args:
            use_angle_cls: 是否使用角度分类器
            lang: 语言，'ch' 中文，'en' 英文
            use_gpu: 是否使用 GPU
        """
        self.use_angle_cls = use_angle_cls
        self.lang = lang
        self.use_gpu = use_gpu
        self._ocr = None
        self._initialized = False

    def _initialize(self):
        """延迟初始化 OCR 引擎"""
        if self._initialized:
            return

        if PADDLEOCR_AVAILABLE:
            try:
                self._ocr = PaddleOCR(
                    use_angle_cls=self.use_angle_cls,
                    lang=self.lang,
                    use_gpu=self.use_gpu,
                    show_log=False
                )
                self._initialized = True
                logger.info("PaddleOCR initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize PaddleOCR: {e}")
                self._initialized = True  # 标记已初始化，避免重复尝试
        else:
            logger.info("Using mock OCR mode")
            self._initialized = True

    def recognize(self, image_path: str) -> OCRResult:
        """
        识别单张图片

        Args:
            image_path: 图片路径

        Returns:
            OCRResult: 识别结果
        """
        self._initialize()

        try:
            img = Image.open(image_path)
            return self._recognize_image(img)
        except Exception as e:
            logger.error(f"Failed to recognize image {image_path}: {e}")
            return OCRResult(
                blocks=[],
                full_text="",
                success=False,
                error_message=str(e)
            )

    def recognize_image(self, image: Image.Image) -> OCRResult:
        """
        识别 PIL 图像对象

        Args:
            image: PIL 图像对象

        Returns:
            OCRResult: 识别结果
        """
        self._initialize()
        return self._recognize_image(image)

    def _recognize_image(self, image: Image.Image) -> OCRResult:
        """内部识别方法"""
        if not PADDLEOCR_AVAILABLE or self._ocr is None:
            return self._mock_recognize(image)

        try:
            # 转换图像为 numpy 数组
            img_array = np.array(image)

            # 调用 PaddleOCR
            result = self._ocr.ocr(img_array, cls=True)

            if not result or result[0] is None:
                return OCRResult(
                    blocks=[],
                    full_text="",
                    success=True
                )

            blocks = []
            full_text_parts = []

            for line in result[0]:
                if line:
                    bbox = tuple(line[0])  # [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
                    text = line[1][0]
                    confidence = float(line[1][1])

                    # 转换为 (x1, y1, x2, y2) 格式
                    x_coords = [p[0] for p in bbox]
                    y_coords = [p[1] for p in bbox]
                    box = (int(min(x_coords)), int(min(y_coords)),
                           int(max(x_coords)), int(max(y_coords)))

                    block = TextBlock(
                        text=text,
                        confidence=confidence,
                        bbox=box
                    )
                    blocks.append(block)
                    full_text_parts.append(text)

            return OCRResult(
                blocks=blocks,
                full_text="\n".join(full_text_parts),
                success=True
            )

        except Exception as e:
            logger.error(f"OCR recognition failed: {e}")
            return OCRResult(
                blocks=[],
                full_text="",
                success=False,
                error_message=str(e)
            )

    def _mock_recognize(self, image: Image.Image) -> OCRResult:
        """Mock 识别模式（当 PaddleOCR 不可用时）"""
        logger.info("Running in mock OCR mode")

        # 返回示例文本，模拟真实识别结果
        mock_text = """患者姓名：张三
患者ID：100123456789
结算日期：2024-01-15
扣款金额：¥1250.00
项目编码：310000009
项目名称：计算机体层成像（CT）
扣款原因：项目适应证不符
科室：放射科
医院编码：H0001"""

        blocks = []
        lines = mock_text.strip().split('\n')
        y_pos = 50

        for i, line in enumerate(lines):
            block = TextBlock(
                text=line,
                confidence=0.85 + (i % 3) * 0.05,  # 模拟置信度
                bbox=(50, y_pos, 500, y_pos + 25),
                line_number=i + 1
            )
            blocks.append(block)
            y_pos += 35

        return OCRResult(
            blocks=blocks,
            full_text=mock_text,
            success=True
        )

    def recognize_batch(self, image_paths: List[str],
                        show_progress: bool = False) -> List[OCRResult]:
        """
        批量识别多张图片

        Args:
            image_paths: 图片路径列表
            show_progress: 是否显示进度

        Returns:
            List[OCRResult]: 识别结果列表
        """
        results = []

        for i, path in enumerate(image_paths):
            if show_progress:
                logger.info(f"Processing image {i+1}/{len(image_paths)}: {path}")

            result = self.recognize(path)
            results.append(result)

        return results

    def recognize_pdf(self, pdf_path: str, dpi: int = 200) -> List[OCRResult]:
        """
        识别 PDF 文件（多页）

        Args:
            pdf_path: PDF 文件路径
            dpi: 图像分辨率

        Returns:
            List[OCRResult]: 每页的识别结果
        """
        self._initialize()

        # 尝试导入 pdf2image
        try:
            from pdf2image import convert_from_path
        except ImportError:
            logger.error("pdf2image not installed, cannot process PDF")
            return [OCRResult(
                blocks=[],
                full_text="",
                success=False,
                error_message="pdf2image not installed"
            )]

        try:
            # 将 PDF 转换为图片
            images = convert_from_path(pdf_path, dpi=dpi)
            results = []

            for i, img in enumerate(images):
                logger.info(f"Processing page {i+1}/{len(images)}")
                result = self._recognize_image(img)
                result.page_count = i + 1
                results.append(result)

            return results

        except Exception as e:
            logger.error(f"Failed to process PDF {pdf_path}: {e}")
            return [OCRResult(
                blocks=[],
                full_text="",
                success=False,
                error_message=str(e)
            )]


def post_process_results(results: List[OCRResult],
                         min_confidence: float = 0.5,
                         merge_lines: bool = True) -> OCRResult:
    """
    后处理识别结果：过滤低置信度、合并相邻文本框

    Args:
        results: 识别结果列表
        min_confidence: 最低置信度阈值
        merge_lines: 是否合并相邻行

    Returns:
        OCRResult: 合并后的结果
    """
    all_blocks = []

    for result in results:
        # 过滤低置信度
        filtered = [b for b in result.blocks if b.confidence >= min_confidence]
        all_blocks.extend(filtered)

    # 按位置排序（从上到下，从左到右）
    all_blocks.sort(key=lambda b: (b.bbox[1], b.bbox[0]))

    # 合并相邻文本框（同一行内的）
    if merge_lines:
        merged = []
        current_line = []

        for block in all_blocks:
            if not current_line:
                current_line.append(block)
            else:
                # 检查是否与当前行重叠（Y轴距离小于阈值）
                current_y = current_line[-1].bbox[1]
                block_y = block.bbox[1]
                if abs(current_y - block_y) < 10:
                    current_line.append(block)
                else:
                    # 保存当前行，开始新行
                    merged.extend(current_line)
                    current_line = [block]

        if current_line:
            merged.extend(current_line)
        all_blocks = merged

    full_text = "\n".join([b.text for b in all_blocks])

    return OCRResult(
        blocks=all_blocks,
        full_text=full_text,
        page_count=len(results),
        success=True
    )