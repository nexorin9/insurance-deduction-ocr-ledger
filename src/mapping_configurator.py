"""
字段映射配置器
动态字段映射系统，通过 YAML 配置文件支持不同地区医保局扣款单格式
"""
from typing import Dict, List, Optional, Any, Callable, Tuple
from dataclasses import dataclass
from pathlib import Path
import re

from .config import Config, FieldMapping, DeductionFormatConfig, get_config


@dataclass
class MappingResult:
    """字段映射结果"""
    success: bool
    mapped_value: Any
    confidence: float  # 0.0 - 1.0
    source_field: str
    target_field: str
    transform_applied: Optional[str] = None
    error_message: Optional[str] = None


class MappingConfigurator:
    """
    字段映射配置器
    提供动态字段映射功能，支持多地医保局格式
    """

    def __init__(self, config: Optional[Config] = None):
        """
        初始化映射配置器

        Args:
            config: Config 实例，如果为 None 则使用全局配置
        """
        self.config = config or get_config()
        self._custom_transforms: Dict[str, Callable] = {}

        # 注册内置转换函数
        self._register_builtin_transforms()

    def _register_builtin_transforms(self):
        """注册内置转换函数"""
        self._custom_transforms = {
            "strip": lambda x: str(x).strip() if x else "",
            "uppercase": lambda x: str(x).upper() if x else "",
            "lowercase": lambda x: str(x).lower() if x else "",
            "date_format": self._transform_date,
            "amount": self._transform_amount,
            "phone": self._transform_phone,
            "id_card": self._transform_id_card,
        }

    def _transform_date(self, value: Any, formats: Optional[List[str]] = None) -> str:
        """日期格式转换"""
        if not value:
            return ""

        value_str = str(value).strip()

        # 尝试多种日期格式
        date_formats = formats or [
            "%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日",
            "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
            "%Y%m%d", "%d/%m/%Y", "%m/%d/%Y"
        ]

        from datetime import datetime
        for fmt in date_formats:
            try:
                dt = datetime.strptime(value_str, fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue

        # 如果无法解析，返回原始值
        return value_str

    def _transform_amount(self, value: Any) -> float:
        """金额转换"""
        if not value:
            return 0.0

        value_str = str(value).strip()

        # 匹配各种金额格式：¥100, 100元, 100.50, ¥1,234.56
        patterns = [
            r"¥\s*([\d,]+\.?\d*)",
            r"([\d,]+\.?\d*)\s*元",
            r"([\d,]+\.?\d*)"
        ]

        for pattern in patterns:
            match = re.search(pattern, value_str)
            if match:
                amount_str = match.group(1).replace(",", "")
                try:
                    return float(amount_str)
                except ValueError:
                    continue

        # 尝试直接转换
        try:
            return float(value_str.replace(",", ""))
        except ValueError:
            return 0.0

    def _transform_phone(self, value: Any) -> str:
        """电话号码转换"""
        if not value:
            return ""
        # 移除非数字字符
        return re.sub(r"\D", "", str(value))

    def _transform_id_card(self, value: Any) -> str:
        """身份证号转换"""
        if not value:
            return ""
        # 移除非数字和字母X的字符
        return re.sub(r"[^0-9X]", "", str(value).upper())

    def register_transform(self, name: str, func: Callable):
        """
        注册自定义转换函数

        Args:
            name: 转换函数名称
            func: 转换函数
        """
        self._custom_transforms[name] = func

    def load_format_from_yaml(self, yaml_path: str) -> bool:
        """
        从 YAML 文件加载格式配置

        Args:
            yaml_path: YAML 配置文件路径

        Returns:
            bool: 加载是否成功
        """
        return self.config.load_from_yaml(yaml_path)

    def get_available_formats(self) -> List[str]:
        """获取所有可用格式列表"""
        return self.config.list_formats()

    def get_format_info(self, format_name: str) -> Optional[DeductionFormatConfig]:
        """
        获取指定格式的详细信息

        Args:
            format_name: 格式名称

        Returns:
            DeductionFormatConfig 或 None
        """
        return self.config.get_format(format_name)

    def map_single_field(
        self,
        source_field: str,
        source_value: Any,
        format_name: str = "default"
    ) -> MappingResult:
        """
        映射单个字段

        Args:
            source_field: 源字段名
            source_value: 源字段值
            format_name: 格式名称

        Returns:
            MappingResult: 映射结果
        """
        format_config = self.config.get_format(format_name)
        if not format_config:
            return MappingResult(
                success=False,
                mapped_value=None,
                confidence=0.0,
                source_field=source_field,
                target_field="",
                error_message=f"未找到格式配置: {format_name}"
            )

        # 查找对应的字段映射
        target_field = None
        transform = None
        for mapping in format_config.field_mappings:
            if mapping.source_field == source_field:
                target_field = mapping.target_field
                transform = mapping.transform
                break

        if not target_field:
            return MappingResult(
                success=False,
                mapped_value=source_value,
                confidence=0.0,
                source_field=source_field,
                target_field="",
                error_message=f"未找到字段映射: {source_field}"
            )

        # 应用转换
        mapped_value = source_value
        confidence = 1.0

        if transform and transform in self._custom_transforms:
            try:
                if transform == "date_format":
                    mapped_value = self._custom_transforms[transform](
                        source_value, format_config.date_formats
                    )
                elif transform == "amount":
                    mapped_value = self._custom_transforms[transform](source_value)
                else:
                    mapped_value = self._custom_transforms[transform](source_value)
            except Exception as e:
                return MappingResult(
                    success=False,
                    mapped_value=source_value,
                    confidence=0.5,
                    source_field=source_field,
                    target_field=target_field,
                    transform_applied=transform,
                    error_message=f"转换失败: {str(e)}"
                )

        return MappingResult(
            success=True,
            mapped_value=mapped_value,
            confidence=confidence,
            source_field=source_field,
            target_field=target_field,
            transform_applied=transform
        )

    def map_fields(
        self,
        ocr_result: Dict[str, Any],
        format_name: str = "default"
    ) -> Tuple[Dict[str, Any], List[MappingResult]]:
        """
        映射多个字段

        Args:
            ocr_result: OCR 识别结果字典 {源字段名: 值}
            format_name: 格式名称

        Returns:
            Tuple[映射后的字典, 映射结果列表]
        """
        mapped_result = {}
        results = []

        format_config = self.config.get_format(format_name)
        if not format_config:
            # 返回原始值，使用默认格式
            for field, value in ocr_result.items():
                result = self.map_single_field(field, value, "default")
                results.append(result)
                if result.success:
                    mapped_result[result.target_field] = result.mapped_value
            return mapped_result, results

        # 逐个字段映射
        for mapping in format_config.field_mappings:
            source_field = mapping.source_field
            if source_field in ocr_result:
                result = self.map_single_field(source_field, ocr_result[source_field], format_name)
                results.append(result)
                if result.success:
                    mapped_result[result.target_field] = result.mapped_value

        return mapped_result, results

    def detect_format(self, ocr_result: Dict[str, Any]) -> str:
        """
        自动检测 OCR 结果所属的格式

        Args:
            ocr_result: OCR 识别结果字典

        Returns:
            str: 检测到的格式名称，如果无法检测则返回 "default"
        """
        best_match_count = 0
        best_format = "default"

        for format_name in self.config.list_formats():
            if format_name == "default":
                continue

            format_config = self.config.get_format(format_name)
            if not format_config:
                continue

            # 计算匹配的字段数量
            match_count = 0
            for mapping in format_config.field_mappings:
                if mapping.source_field in ocr_result:
                    match_count += 1

            if match_count > best_match_count:
                best_match_count = match_count
                best_format = format_name

        return best_format

    def auto_map(self, ocr_result: Dict[str, Any]) -> Tuple[Dict[str, Any], List[MappingResult], str]:
        """
        自动检测格式并映射字段

        Args:
            ocr_result: OCR 识别结果字典

        Returns:
            Tuple[映射后的字典, 映射结果列表, 检测到的格式名称]
        """
        detected_format = self.detect_format(ocr_result)
        mapped_result, results = self.map_fields(ocr_result, detected_format)
        return mapped_result, results, detected_format


def create_configurator(
    config_path: Optional[str] = None,
    format_name: Optional[str] = None
) -> MappingConfigurator:
    """
    创建映射配置器的便捷函数

    Args:
        config_path: 可选的配置文件路径
        format_name: 可选的默认格式名称

    Returns:
        MappingConfigurator 实例
    """
    configurator = MappingConfigurator()

    if config_path and Path(config_path).exists():
        configurator.load_format_from_yaml(config_path)

    return configurator