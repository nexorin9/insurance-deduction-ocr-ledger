"""图像预处理模块：灰度化、降噪、倾斜校正、边框检测"""
from typing import Optional
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
from scipy import ndimage


class ImagePreprocessor:
    """图像预处理器 - 提供统一的图像预处理接口"""

    def __init__(self):
        self.last_processed_image: Optional[Image.Image] = None

    def process(self, image_path: str) -> Image.Image:
        """
        处理图片文件，返回预处理后的图像

        Args:
            image_path: 图片路径

        Returns:
            预处理后的 PIL Image 对象
        """
        image = Image.open(image_path)
        self.last_processed_image = preprocess_deduction_image(image)
        return self.last_processed_image

    def process_image(self, image: Image.Image) -> Image.Image:
        """
        处理 PIL Image 对象

        Args:
            image: PIL Image 对象

        Returns:
            预处理后的图像
        """
        self.last_processed_image = preprocess_deduction_image(image)
        return self.last_processed_image


def to_grayscale(image: Image.Image) -> Image.Image:
    """将彩色图像转换为灰度图

    Args:
        image: PIL 图像对象

    Returns:
        灰度化后的 PIL 图像对象
    """
    return image.convert('L')


def denoise(image: Image.Image, kernel_size: int = 3) -> Image.Image:
    """中值滤波降噪

    Args:
        image: PIL 图像对象
        kernel_size: 滤波核大小，必须为奇数

    Returns:
        降噪后的图像
    """
    if kernel_size % 2 == 0:
        kernel_size += 1
    return image.filter(ImageFilter.MedianFilter(size=kernel_size))


def correct_skew(image: Image.Image, threshold: int = 30) -> Image.Image:
    """检测并校正图像倾斜

    使用 SciPy 边缘检测和投影法检测角度，计算倾斜角并进行仿射变换校正。

    Args:
        image: PIL 图像对象
        threshold: 霍夫变换直线检测阈值（此参数保留但当前实现未使用）

    Returns:
        倾斜校正后的 PIL 图像对象
    """
    # 转换为 numpy 数组
    img_array = np.array(image, dtype=np.float32)

    # 使用 Sobel 边缘检测
    edges_x = ndimage.sobel(img_array, axis=0)
    edges_y = ndimage.sobel(img_array, axis=1)
    edges = np.sqrt(edges_x**2 + edges_y**2)

    # 归一化
    if edges.max() > 0:
        edges = (edges / edges.max() * 255).astype(np.uint8)
    else:
        edges = edges.astype(np.uint8)

    # 计算水平投影
    projection = edges.sum(axis=0)

    # 使用峰谷检测估算倾斜
    # 计算相邻元素的差分
    diff = np.diff(projection)

    # 找到主要的峰（文字行所在位置）
    # 这里简化处理：如果图像主要是白色背景+黑色文字，
    # 投影的低谷区域对应文字行间隙
    # 通过检测周期估算倾角
    mean_val = np.mean(diff)
    std_val = np.std(diff)

    # 简化：检测整体偏移
    # 比较左半部和右半部的投影重心
    mid = len(projection) // 2
    left_center = np.argmax(projection[:mid]) if mid > 0 else 0
    right_center = np.argmax(projection[mid:]) + mid if mid < len(projection) else mid

    # 估算角度
    delta_x = right_center - left_center
    delta_y = mid
    angle = np.degrees(np.arctan2(delta_x, delta_y))

    # 如果角度过小，不进行校正
    if abs(angle) < 0.5:
        return image

    # 执行旋转
    h, w = img_array.shape[:2]
    center = (w / 2, h / 2)

    # 构建旋转矩阵
    angle_rad = np.radians(angle)
    cos_a = np.cos(angle_rad)
    sin_a = np.sin(angle_rad)

    # 旋转后的四角坐标
    corners = np.array([
        [-w/2, -h/2],
        [w/2, -h/2],
        [w/2, h/2],
        [-w/2, h/2]
    ])

    # 应用旋转
    rotated_corners = np.array([
        [cos_a * cx - sin_a * cy + center[0],
         sin_a * cx + cos_a * cy + center[1]]
        for cx, cy in corners
    ])

    # 计算旋转后图像范围
    min_coords = rotated_corners.min(axis=0)
    max_coords = rotated_corners.max(axis=0)
    new_w = int(max_coords[0] - min_coords[0])
    new_h = int(max_coords[1] - min_coords[1])

    # 创建旋转后的图像
    rotated_array = ndimage.rotate(img_array, angle, reshape=False, mode='constant', cval=255)

    # 裁剪到合理范围
    if rotated_array.ndim == 3:
        result = Image.fromarray(rotated_array.astype(np.uint8))
    else:
        result = Image.fromarray(rotated_array.astype(np.uint8))

    # 如果尺寸变化太大，返回原图（因为可能是纯色图像无需校正）
    if abs(result.size[0] - w) > w * 0.5 or abs(result.size[1] - h) > h * 0.5:
        return image

    return result


def detect_border(image: Image.Image) -> dict:
    """检测图像边框，验证扣款单格式

    使用边缘检测和轮廓分析识别图像中的文档边框，判断是否为有效扣款单。

    Args:
        image: PIL 图像对象

    Returns:
        包含边框信息的字典:
            - has_border: 是否有有效边框
            - aspect_ratio: 宽高比
            - border_area_ratio: 边框面积占比
            - corners: 四个角点坐标
    """
    img_array = np.array(image, dtype=np.float32)

    # 边缘检测
    edges_x = ndimage.sobel(img_array, axis=0)
    edges_y = ndimage.sobel(img_array, axis=1)
    edges = np.sqrt(edges_x**2 + edges_y**2)
    # 归一化
    if edges.max() > 0:
        edges = (edges / edges.max() * 255).astype(np.uint8)
    else:
        edges = edges.astype(np.uint8)

    # 二值化
    threshold_val = np.mean(edges) + np.std(edges)
    binary = (edges > threshold_val).astype(np.uint8) * 255

    # 找到高梯度值的边缘线
    # 通过投影法找到边缘位置
    h_projection = binary.sum(axis=1)
    v_projection = binary.sum(axis=0)

    # 找边缘（梯度突变点）
    h_diff = np.diff(h_projection)
    v_diff = np.diff(v_projection)

    # 找上、下、左、右边缘
    top_edge = np.argmax(np.abs(h_diff) > np.mean(np.abs(h_diff)) * 2) if len(h_diff) > 0 else 0
    bottom_edge = len(h_diff) - np.argmax(np.abs(h_diff[::-1]) > np.mean(np.abs(h_diff)) * 2) - 1 if len(h_diff) > 0 else binary.shape[0] - 1

    # 上边缘粗略估计
    search_range = binary.shape[0] // 10
    top_candidates = np.where(h_diff[:binary.shape[0]//2] < -np.std(h_diff))[0]
    top_edge = top_candidates[0] if len(top_candidates) > 0 else 0

    bottom_candidates = np.where(h_diff[binary.shape[0]//2:] < -np.std(h_diff))[0]
    bottom_edge = binary.shape[0]//2 + bottom_candidates[0] if len(bottom_candidates) > 0 else binary.shape[0] - 1

    left_candidates = np.where(v_diff[:binary.shape[1]//2] < -np.std(v_diff))[0]
    left_edge = left_candidates[0] if len(left_candidates) > 0 else 0

    right_candidates = np.where(v_diff[binary.shape[1]//2:] < -np.std(v_diff))[0]
    right_edge = binary.shape[1]//2 + right_candidates[0] if len(right_candidates) > 0 else binary.shape[1] - 1

    # 计算边框信息
    border_h = bottom_edge - top_edge
    border_w = right_edge - left_edge
    aspect_ratio = border_w / border_h if border_h > 0 else 0

    image_area = image.size[0] * image.size[1]
    border_area = border_h * border_w
    area_ratio = border_area / image_area if image_area > 0 else 0

    corners = [
        (int(left_edge), int(top_edge)),
        (int(right_edge), int(top_edge)),
        (int(right_edge), int(bottom_edge)),
        (int(left_edge), int(bottom_edge))
    ]

    # 判断是否有有效边框
    has_border = (
        area_ratio > 0.3 and
        0.3 < aspect_ratio < 3.0 and
        border_h > 20 and
        border_w > 20
    )

    return {
        "has_border": has_border,
        "aspect_ratio": aspect_ratio,
        "border_area_ratio": area_ratio,
        "corners": corners
    }


def preprocess_deduction_image(image: Image.Image) -> Image.Image:
    """扣款单图像完整预处理流程

    依次执行灰度化、降噪、倾斜校正，返回可直接用于 OCR 的图像。

    Args:
        image: 原始 PIL 图像对象

    Returns:
        预处理后的图像
    """
    # 灰度化
    gray = to_grayscale(image)

    # 降噪
    denoised = denoise(gray)

    # 倾斜校正
    corrected = correct_skew(denoised)

    return corrected