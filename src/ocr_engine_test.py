"""
OCR Engine 测试模块
"""
import pytest
from pathlib import Path
from PIL import Image
import sys

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from ocr_engine import OCREngine, OCRResult, TextBlock, post_process_results


class TestOCREngine:
    """OCR 引擎测试类"""

    def test_initialization(self):
        """测试引擎初始化"""
        engine = OCREngine()
        assert engine.use_angle_cls == True
        assert engine.lang == 'ch'
        assert engine.use_gpu == False
        assert engine._initialized == False

    def test_lazy_initialization(self):
        """测试延迟初始化"""
        engine = OCREngine()
        # 在初始化前不应有 _ocr 对象
        assert engine._ocr is None
        # 手动触发初始化
        engine._initialize()
        # 初始化后应该标记为已初始化
        assert engine._initialized == True

    def test_mock_recognize_image(self):
        """测试 Mock 模式图像识别"""
        engine = OCREngine()
        # 创建测试图像
        test_image = Image.new('RGB', (600, 400), color='white')

        # 识别
        result = engine.recognize_image(test_image)

        # 验证结果
        assert isinstance(result, OCRResult)
        assert result.success == True
        assert len(result.blocks) > 0
        assert "患者姓名" in result.full_text
        assert "张三" in result.full_text

    def test_mock_result_has_blocks(self):
        """测试 Mock 结果包含文本块"""
        engine = OCREngine()
        test_image = Image.new('RGB', (600, 400), color='white')
        result = engine.recognize_image(test_image)

        # 验证文本块属性
        for block in result.blocks:
            assert isinstance(block, TextBlock)
            assert block.text
            assert 0 <= block.confidence <= 1
            assert len(block.bbox) == 4

    def test_mock_confidence_range(self):
        """测试 Mock 置信度范围"""
        engine = OCREngine()
        test_image = Image.new('RGB', (600, 400), color='white')
        result = engine.recognize_image(test_image)

        for block in result.blocks:
            assert 0.5 <= block.confidence <= 1.0

    def test_textblock_dataclass(self):
        """测试 TextBlock 数据类"""
        block = TextBlock(
            text="测试文本",
            confidence=0.95,
            bbox=(10, 20, 100, 40),
            line_number=1
        )
        assert block.text == "测试文本"
        assert block.confidence == 0.95
        assert block.bbox == (10, 20, 100, 40)
        assert block.line_number == 1

    def test_ocrresult_dataclass(self):
        """测试 OCRResult 数据类"""
        result = OCRResult(
            blocks=[],
            full_text="",
            page_count=1,
            success=True
        )
        assert result.blocks == []
        assert result.full_text == ""
        assert result.page_count == 1
        assert result.success == True

    def test_post_process_empty_results(self):
        """测试空结果后处理"""
        results = []
        processed = post_process_results(results)
        assert processed.full_text == ""
        assert len(processed.blocks) == 0

    def test_post_process_with_results(self):
        """测试有结果的后处理"""
        # 创建模拟结果
        block1 = TextBlock(text="第一行", confidence=0.9, bbox=(10, 10, 100, 30), line_number=1)
        block2 = TextBlock(text="第二行", confidence=0.8, bbox=(10, 40, 100, 60), line_number=2)

        result1 = OCRResult(blocks=[block1], full_text="第一行", page_count=1)
        result2 = OCRResult(blocks=[block2], full_text="第二行", page_count=1)

        processed = post_process_results([result1, result2])

        assert len(processed.blocks) == 2
        assert "第一行" in processed.full_text
        assert "第二行" in processed.full_text

    def test_post_process_confidence_filter(self):
        """测试置信度过滤"""
        block1 = TextBlock(text="高置信度", confidence=0.9, bbox=(10, 10, 100, 30))
        block2 = TextBlock(text="低置信度", confidence=0.3, bbox=(10, 40, 100, 60))

        result = OCRResult(blocks=[block1, block2], full_text="高置信度\n低置信度")

        processed = post_process_results([result], min_confidence=0.5)
        assert len(processed.blocks) == 1
        assert processed.blocks[0].text == "高置信度"

    def test_batch_recognition_mock(self):
        """测试批量识别（Mock模式）"""
        engine = OCREngine()

        # 创建测试图像（使用 recognize_image 而非文件路径）
        images = [
            Image.new('RGB', (600, 400), color='white'),
            Image.new('RGB', (600, 400), color='white')
        ]

        # 批量识别 - 使用 recognize_image 而不是 recognize（后者需要文件路径）
        results = []
        for img in images:
            result = engine.recognize_image(img)
            results.append(result)

        assert len(results) == 2
        for result in results:
            assert isinstance(result, OCRResult)
            assert result.success == True


class TestOCREngineEdgeCases:
    """OCR 引擎边界情况测试"""

    def test_empty_image(self):
        """测试空图像"""
        engine = OCREngine()
        result = engine.recognize_image(Image.new('RGB', (100, 100)))
        assert result.success == True

    def test_grayscale_image(self):
        """测试灰度图像"""
        engine = OCREngine()
        img = Image.new('L', (200, 100), color=128)
        result = engine.recognize_image(img)
        assert result.success == True

    def test_single_pixel_image(self):
        """测试单像素图像"""
        engine = OCREngine()
        img = Image.new('RGB', (1, 1), color='red')
        result = engine.recognize_image(img)
        # 应该仍然返回成功，只是没有内容
        assert result.success == True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])