"""
规则引擎模块
实现申诉可行性评分规则
"""
import yaml
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from src.models import (
    DifferenceRecord, DifferenceType, AppealScore, AppealLevel,
    DeductionItem, HISRecord
)
from src.config import get_config, InsuranceCatalogItem


@dataclass
class RuleResult:
    """规则检查结果"""
    passed: bool                    # 是否通过
    score_delta: int                # 分数变化（正负）
    reason: str                     # 原因说明
    rule_name: str                  # 规则名称


class RuleEngine:
    """申诉可行性评分规则引擎"""

    def __init__(self, catalog_yaml_path: Optional[str] = None):
        """
        初始化规则引擎

        Args:
            catalog_yaml_path: 医保目录 YAML 文件路径
        """
        self.config = get_config()
        self.catalog: Dict[str, InsuranceCatalogItem] = {}
        self.indication_rules: Dict[str, List[str]] = {}  # item_code -> valid ICD codes

        if catalog_yaml_path and Path(catalog_yaml_path).exists():
            self._load_catalog(catalog_yaml_path)
        else:
            self._load_default_catalog()

    def _load_default_catalog(self):
        """加载默认医保目录（内嵌模拟数据）"""
        # 常用医保目录项目（模拟数据）
        default_items = [
            InsuranceCatalogItem("C001", "血常规检查", "检验", 25.0, ["A01", "A02", "B01"]),
            InsuranceCatalogItem("C002", "尿常规检查", "检验", 20.0, ["A01", "A02", "B01"]),
            InsuranceCatalogItem("C003", "生化全套检查", "检验", 180.0, ["A01", "A02", "C01"]),
            InsuranceCatalogItem("B001", "肺部CT检查", "影像", 400.0, ["J01", "J02", "J03"]),
            InsuranceCatalogItem("B002", "腹部B超检查", "影像", 120.0, ["D01", "D02", "D03"]),
            InsuranceCatalogItem("A001", "普通门诊诊查费", "诊疗", 10.0, ["A01"]),
            InsuranceCatalogItem("A002", "专家门诊诊查费", "诊疗", 30.0, ["A02"]),
            InsuranceCatalogItem("D001", "住院诊查费", "诊疗", 15.0, ["B01"]),
            InsuranceCatalogItem("M001", "阿莫西林胶囊", "药品", 15.0, ["I01", "I02"]),
            InsuranceCatalogItem("M002", "布洛芬缓释片", "药品", 12.0, ["K01", "K02"]),
            InsuranceCatalogItem("S001", "阑尾切除术", "手术", 1200.0, ["M01"]),
            InsuranceCatalogItem("S002", "胆囊切除术", "手术", 2500.0, ["M02"]),
        ]

        for item in default_items:
            self.catalog[item.code] = item
            self.indication_rules[item.code] = item.indication

    def _load_catalog(self, yaml_path: str) -> bool:
        """
        从 YAML 文件加载医保目录

        Args:
            yaml_path: YAML 文件路径

        Returns:
            bool: 加载是否成功
        """
        try:
            path = Path(yaml_path)
            if not path.exists():
                return False

            with open(path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)

            if not data or 'catalog' not in data:
                return False

            for item_data in data['catalog']:
                item = InsuranceCatalogItem(
                    code=item_data.get('code', ''),
                    name=item_data.get('name', ''),
                    category=item_data.get('category', ''),
                    standard_amount=float(item_data.get('standard_amount', 0.0)),
                    indication=item_data.get('indication', [])
                )
                self.catalog[item.code] = item
                self.indication_rules[item.code] = item.indication

            return True
        except Exception:
            return False

    def get_catalog_item(self, item_code: str) -> Optional[InsuranceCatalogItem]:
        """获取医保目录条目"""
        return self.catalog.get(item_code)

    def is_item_in_catalog(self, item_code: str) -> bool:
        """检查项目是否在医保目录内"""
        return item_code in self.catalog

    def check_indication(self, item_code: str, icd_code: str) -> bool:
        """
        检查适应证是否匹配

        Args:
            item_code: 医保项目编码
            icd_code: ICD 诊断编码

        Returns:
            bool: 是否符合适应证
        """
        valid_icds = self.indication_rules.get(item_code, [])
        if not valid_icds:
            # 没有适应证规则，默认通过
            return True
        return icd_code in valid_icds

    def check_amount_valid(self, item_code: str, amount: float) -> Tuple[bool, float]:
        """
        检查金额是否符合标准

        Args:
            item_code: 医保项目编码
            amount: 实际金额

        Returns:
            (是否合规, 差异金额)
        """
        item = self.catalog.get(item_code)
        if not item:
            # 目录外项目，无法判断
            return True, 0.0

        diff = abs(amount - item.standard_amount)
        # 允许 10% 的浮动范围
        tolerance = item.standard_amount * 0.1
        return diff <= tolerance, diff

    def apply_rules(self, record: DifferenceRecord, icd_code: Optional[str] = None) -> AppealScore:
        """
        对差异记录应用规则，计算申诉评分

        Args:
            record: 差异记录
            icd_code: ICD 诊断编码（可选）

        Returns:
            AppealScore: 申诉评分详情
        """
        total_score = 100
        deductions: List[str] = []

        # 初始化各项得分
        catalog_match = 100
        indication_match = 100
        amount_valid = 100
        documentation = 100

        # 规则1：检查项目是否在医保目录
        if record.difference_type in (DifferenceType.ONLY_IN_DEDUCTION, DifferenceType.PROJECT_DIFF):
            if not self.is_item_in_catalog(record.item_code):
                catalog_match = 0
                deductions.append(f"项目编码 {record.item_code} 不在医保目录内")
                total_score -= 50

        # 规则2：检查适应证（如果提供了 ICD 编码）
        if icd_code and record.deduction_item:
            item_code = record.deduction_item.item_code or record.item_code
            if not self.check_indication(item_code, icd_code):
                indication_match = 0
                deductions.append(f"项目 {item_code} 不符合 ICD {icd_code} 的适应证")
                total_score -= 30

        # 规则3：检查金额合规性
        if record.difference_type == DifferenceType.AMOUNT_DIFF:
            is_valid, diff_amount = self.check_amount_valid(record.item_code, record.his_amount)
            if not is_valid:
                amount_valid = max(0, 100 - int(diff_amount / 10))
                deductions.append(f"金额超出标准范围，超出 {diff_amount:.2f} 元")
                total_score -= (100 - amount_valid)

        # 规则4：检查文档完整性（根据 OCR 置信度）
        if record.deduction_item and record.deduction_item.ocr_confidence > 0:
            if record.deduction_item.ocr_confidence < 0.7:
                documentation = 50
                deductions.append(f"OCR 识别置信度较低（{record.deduction_item.ocr_confidence:.0%}）")
                total_score -= 20
            elif record.deduction_item.ocr_confidence < 0.85:
                documentation = 80
                deductions.append(f"OCR 识别置信度一般（{record.deduction_item.ocr_confidence:.0%}）")
                total_score -= 10

        # 规则5：差异类型附加规则
        if record.difference_type == DifferenceType.ONLY_IN_DEDUCTION:
            # 仅扣款单有的项目，可能是医院漏计
            deductions.append("此项目仅在扣款单中存在，HIS 无对应记录")
            total_score -= 20
        elif record.difference_type == DifferenceType.ONLY_IN_HIS:
            # 仅 HIS 有的项目，可能是扣款单漏录
            deductions.append("此项目仅在 HIS 中存在，扣款单无记录")
            total_score -= 15

        # 确保总分在 0-100 范围内
        total_score = max(0, min(100, total_score))

        # 确定申诉级别
        if total_score >= 80:
            appeal_level = AppealLevel.HIGH
            recommendation = "建议申诉：该项目有较高可行性"
        elif total_score >= 50:
            appeal_level = AppealLevel.MEDIUM
            recommendation = "可考虑申诉：需补充材料佐证"
        else:
            appeal_level = AppealLevel.LOW
            recommendation = "不建议申诉：可行性较低"

        # 生成评分总结
        summary_parts = []
        if catalog_match < 100:
            summary_parts.append(f"目录匹配得分：{catalog_match}")
        if indication_match < 100:
            summary_parts.append(f"适应证匹配得分：{indication_match}")
        if amount_valid < 100:
            summary_parts.append(f"金额合规得分：{amount_valid}")
        if documentation < 100:
            summary_parts.append(f"文档完整得分：{documentation}")

        summary = "；".join(summary_parts) if summary_parts else "各项检查均通过"

        return AppealScore(
            total_score=total_score,
            appeal_level=appeal_level,
            catalog_match=catalog_match,
            indication_match=indication_match,
            amount_valid=amount_valid,
            documentation=documentation,
            deductions=deductions,
            summary=summary,
            recommendation=recommendation
        )

    def score_record(self, record: DifferenceRecord, icd_code: Optional[str] = None) -> int:
        """
        快速评分（仅返回总分）

        Args:
            record: 差异记录
            icd_code: ICD 诊断编码

        Returns:
            int: 申诉可行性评分（0-100）
        """
        return self.apply_rules(record, icd_code).total_score


def create_rule_engine(catalog_yaml_path: Optional[str] = None) -> RuleEngine:
    """
    工厂函数：创建规则引擎实例

    Args:
        catalog_yaml_path: 医保目录 YAML 文件路径

    Returns:
        RuleEngine: 规则引擎实例
    """
    return RuleEngine(catalog_yaml_path)