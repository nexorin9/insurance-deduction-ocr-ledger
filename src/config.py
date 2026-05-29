"""
配置模块
定义字段映射配置，支持多地医保局扣款单格式
"""
import yaml
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field


@dataclass
class FieldMapping:
    """字段映射配置"""
    source_field: str           # 源字段名（扣款单原始字段）
    target_field: str           # 目标字段名（标准字段）
    transform: Optional[str] = None  # 转换规则（如 "date_format", "strip", "uppercase"）
    default: Optional[str] = None   # 默认值


@dataclass
class DeductionFormatConfig:
    """扣款单格式配置"""
    name: str                  # 格式名称（如 "北京医保局"、"上海医保局"）
    version: str = "1.0"       # 版本号
    field_mappings: List[FieldMapping] = field(default_factory=list)  # 字段映射列表
    date_formats: List[str] = field(default_factory=lambda: ["%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日"])  # 支持的日期格式
    amount_patterns: List[str] = field(default_factory=lambda: [
        r"¥\s*(\d+\.?\d*)",
        r"(\d+\.?\d*)\s*元",
        r"(\d+\.?\d*)"
    ])  # 金额匹配模式


@dataclass
class InsuranceCatalogItem:
    """医保目录条目"""
    code: str                  # 项目编码
    name: str                  # 项目名称
    category: str              # 类别
    standard_amount: float    # 标准金额
    indication: List[str] = field(default_factory=list)  # 适应证列表


class Config:
    """配置管理类"""

    # 默认内置格式配置
    BUILTIN_FORMATS: Dict[str, DeductionFormatConfig] = {
        "default": DeductionFormatConfig(
            name="默认格式",
            field_mappings=[
                FieldMapping("患者姓名", "patient_name", "strip"),
                FieldMapping("患者ID", "patient_id", "strip"),
                FieldMapping("身份证号", "patient_id", "strip"),  # 备选
                FieldMapping("结算日期", "settlement_date", "date_format"),
                FieldMapping("扣款金额", "settlement_amount", "amount"),
                FieldMapping("项目编码", "item_code", "strip"),
                FieldMapping("项目名称", "item_name", "strip"),
                FieldMapping("扣款原因", "deduction_reason_desc", "strip"),
                FieldMapping("科室", "department", "strip"),
                FieldMapping("医院编码", "hospital_code", "strip"),
            ]
        ),
        "beijing": DeductionFormatConfig(
            name="北京医保局格式",
            field_mappings=[
                FieldMapping("姓名", "patient_name", "strip"),
                FieldMapping("身份证", "patient_id", "strip"),
                FieldMapping("结算时间", "settlement_date", "date_format"),
                FieldMapping("扣除金额", "settlement_amount", "amount"),
                FieldMapping("医保项目编码", "item_code", "strip"),
                FieldMapping("项目名称", "item_name", "strip"),
                FieldMapping("扣除原因", "deduction_reason_desc", "strip"),
                FieldMapping("开单科室", "department", "strip"),
            ]
        ),
        "shanghai": DeductionFormatConfig(
            name="上海医保局格式",
            field_mappings=[
                FieldMapping("患者姓名", "patient_name", "strip"),
                FieldMapping("市民卡号", "patient_id", "strip"),
                FieldMapping("结算日期", "settlement_date", "date_format"),
                FieldMapping("扣款额", "settlement_amount", "amount"),
                FieldMapping("医疗项目编码", "item_code", "strip"),
                FieldMapping("项目名称", "item_name", "strip"),
                FieldMapping("扣款事由", "deduction_reason_desc", "strip"),
                FieldMapping("科室名称", "department", "strip"),
            ]
        ),
        "guangdong": DeductionFormatConfig(
            name="广东医保局格式",
            field_mappings=[
                FieldMapping("姓名", "patient_name", "strip"),
                FieldMapping("社保卡号", "patient_id", "strip"),
                FieldMapping("记账日期", "settlement_date", "date_format"),
                FieldMapping("扣减金额", "settlement_amount", "amount"),
                FieldMapping("项目代码", "item_code", "strip"),
                FieldMapping("项目名", "item_name", "strip"),
                FieldMapping("扣款原因", "deduction_reason_desc", "strip"),
                FieldMapping("执行科室", "department", "strip"),
            ]
        ),
    }

    def __init__(self):
        self.formats: Dict[str, DeductionFormatConfig] = {}
        self.custom_mappings: Dict[str, List[FieldMapping]] = {}
        self._load_builtin_formats()

    def _load_builtin_formats(self):
        """加载内置格式配置"""
        for key, config in self.BUILTIN_FORMATS.items():
            self.formats[key] = config

    def load_from_yaml(self, yaml_path: str) -> bool:
        """
        从 YAML 文件加载自定义格式配置

        Args:
            yaml_path: YAML 配置文件路径

        Returns:
            bool: 加载是否成功
        """
        try:
            path = Path(yaml_path)
            if not path.exists():
                return False

            with open(path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)

            if not data:
                return False

            # 解析格式配置
            if 'formats' in data:
                for fmt_name, fmt_data in data['formats'].items():
                    mappings = []
                    for mp in fmt_data.get('field_mappings', []):
                        mappings.append(FieldMapping(
                            source_field=mp.get('source', ''),
                            target_field=mp.get('target', ''),
                            transform=mp.get('transform'),
                            default=mp.get('default')
                        ))
                    config = DeductionFormatConfig(
                        name=fmt_data.get('name', fmt_name),
                        version=fmt_data.get('version', '1.0'),
                        field_mappings=mappings,
                        date_formats=fmt_data.get('date_formats', self.BUILTIN_FORMATS['default'].date_formats),
                        amount_patterns=fmt_data.get('amount_patterns', self.BUILTIN_FORMATS['default'].amount_patterns)
                    )
                    self.formats[fmt_name] = config

            return True
        except Exception:
            return False

    def get_format(self, format_name: str) -> Optional[DeductionFormatConfig]:
        """
        获取指定格式的配置

        Args:
            format_name: 格式名称

        Returns:
            DeductionFormatConfig 或 None
        """
        return self.formats.get(format_name)

    def list_formats(self) -> List[str]:
        """列出所有可用格式"""
        return list(self.formats.keys())

    def add_custom_mapping(self, format_name: str, mappings: List[FieldMapping]):
        """
        添加自定义字段映射

        Args:
            format_name: 格式名称
            mappings: 字段映射列表
        """
        self.custom_mappings[format_name] = mappings
        if format_name not in self.formats:
            self.formats[format_name] = DeductionFormatConfig(
                name=f"自定义格式 - {format_name}",
                field_mappings=mappings
            )
        else:
            self.formats[format_name].field_mappings.extend(mappings)


# 全局配置实例
_config_instance: Optional[Config] = None


def get_config() -> Config:
    """获取全局配置实例"""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config()
    return _config_instance


def load_config_from_yaml(yaml_path: str) -> bool:
    """
    从 YAML 文件加载配置

    Args:
        yaml_path: YAML 配置文件路径

    Returns:
        bool: 加载是否成功
    """
    return get_config().load_from_yaml(yaml_path)