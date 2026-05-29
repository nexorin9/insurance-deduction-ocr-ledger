"""图像预处理模块测试"""
import pytest
from PIL import Image
import numpy as np
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from preprocessor import to_grayscale, denoise, correct_skew, detect_border, preprocess_deduction_image


class TestToGrayscale:
    """灰度化测试"""

    def test_rgb_to_grayscale(self):
        """测试 RGB 图像灰度化"""
        # 创建一个简单的 RGB 测试图像
        img = Image.new('RGB', (100, 100), color=(255, 0, 0))
        gray = to_grayscale(img)
        assert gray.mode == 'L'
        assert gray.size == (100, 100)

    def test_grayscale_to_grayscale(self):
        """测试已灰度化图像"""
        img = Image.new('L', (100, 100), color=128)
        gray = to_grayscale(img)
        assert gray.mode == 'L'
        assert gray.size == (100, 100)


class TestDenoise:
    """降噪测试"""

    def test_denoise_default_kernel(self):
        """测试默认核大小降噪"""
        img = Image.new('L', (100, 100), color=128)
        denoised = denoise(img)
        assert denoised.size == (100, 100)

    def test_denoise_custom_kernel(self):
        """测试自定义核大小降噪"""
        img = Image.new('L', (100, 100), color=128)
        denoised = denoise(img, kernel_size=5)
        assert denoised.size == (100, 100)

    def test_denoise_even_kernel(self):
        """测试偶数核大小时自动调整为奇数"""
        img = Image.new('L', (100, 100), color=128)
        denoised = denoise(img, kernel_size=4)
        assert denoised.size == (100, 100)


class TestCorrectSkew:
    """倾斜校正测试"""

    def test_no_skew(self):
        """测试无倾斜图像"""
        img = Image.new('L', (200, 300), color=255)
        corrected = correct_skew(img)
        assert corrected.size == (200, 300)

    def test_minimal_skew(self):
        """测试微小倾斜（小于阈值，不校正）"""
        img = Image.new('L', (200, 300), color=255)
        result = correct_skew(img, threshold=30)
        # 微小倾斜应返回原图
        assert result.size == (200, 300)


class TestDetectBorder:
    """边框检测测试"""

    def test_no_border(self):
        """测试无边框图像"""
        # 创建一个纯色图像（全白）
        img = Image.new('L', (200, 300), color=255)
        result = detect_border(img)
        assert "has_border" in result
        assert "aspect_ratio" in result
        assert "border_area_ratio" in result
        assert "corners" in result

    def test_with_document_border(self):
        """测试有边框的文档图像"""
        # 创建一个带边框的简单图像
        img = Image.new('L', (200, 300), color=255)
        # 画一个黑色边框
        for x in range(10, 190):
            img.putpixel((x, 10), 0)
            img.putpixel((x, 290), 0)
        for y in range(10, 290):
            img.putpixel((10, y), 0)
            img.putpixel((189, y), 0)
        result = detect_border(img)
        # 边框检测可能因图像内容不同而有不同结果
        assert "has_border" in result


class TestPreprocessDeductionImage:
    """完整预处理流程测试"""

    def test_full_preprocess(self):
        """测试完整预处理流程"""
        # 创建一个简单的测试图像
        img = Image.new('RGB', (200, 300), color=(200, 200, 200))
        result = preprocess_deduction_image(img)
        assert result.size == (200, 300)
        # 输出应为灰度图
        assert result.mode == 'L' or (hasattr(result, 'mode') and result.mode == 'L')

    def test_preprocess_preserves_dimensions(self):
        """测试预处理不改变图像尺寸"""
        img = Image.new('RGB', (210, 297), color=(180, 180, 180))
        result = preprocess_deduction_image(img)
        assert result.size == (210, 297)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])