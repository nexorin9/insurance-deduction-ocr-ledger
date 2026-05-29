"""
HTML 报告生成模块
生成带可视化图表的 HTML 异议台账报告
"""
import json
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.models import DifferenceRecord, DifferenceType, AppealLevel
from src.logger import get_logger

logger = get_logger(__name__)


class HtmlReportGenerator:
    """HTML 报告生成器"""

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化报告生成器

        Args:
            template_dir: 模板目录路径，默认为 templates/
        """
        if template_dir is None:
            template_dir = Path(__file__).parent.parent / "templates"
        else:
            template_dir = Path(template_dir)

        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        logger.info(f"HTML 报告生成器初始化，模板目录: {template_dir}")

    def generate_report(self,
                       records: List[DifferenceRecord],
                       output_path: str,
                       data_source: str = "扣款单 OCR + HIS 数据") -> str:
        """
        生成 HTML 报告

        Args:
            records: 差异记录列表
            output_path: 输出文件路径
            data_source: 数据来源描述

        Returns:
            生成的报告文件路径
        """
        logger.info(f"开始生成 HTML 报告，记录数: {len(records)}")

        # 准备汇总数据
        summary = self._calculate_summary(records)

        # 准备图表数据
        score_distribution = self._calculate_score_distribution(records)
        department_distribution = self._calculate_department_distribution(records)
        diff_type_distribution = self._calculate_diff_type_distribution(records)

        # 准备记录数据
        record_data = []
        for record in records:
            record_data.append({
                "patient_id": record.patient_id,
                "patient_name": self._get_patient_name(record),
                "settlement_date": record.settlement_date.isoformat() if record.settlement_date else "",
                "item_code": record.item_code,
                "item_name": self._get_item_name(record),
                "deduction_amount": record.deduction_amount,
                "his_amount": record.his_amount,
                "amount_diff": record.amount_diff,
                "difference_type": record.difference_type.value if record.difference_type else "未知",
                "appeal_score": record.appeal_score,
                "appeal_level": self._get_appeal_level(record.appeal_score).value,
                "deduction_reason": self._get_deduction_reason(record)
            })

        # 渲染模板
        template = self.env.get_template("ledger_report.html")
        html_content = template.render(
            generation_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            data_source=data_source,
            summary=summary,
            records=record_data,
            score_distribution=score_distribution,
            department_distribution=department_distribution,
            diff_type_distribution=diff_type_distribution
        )

        # 写入文件
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logger.info(f"HTML 报告已生成: {output_path}")
        return str(output_path)

    def _calculate_summary(self, records: List[DifferenceRecord]) -> Dict[str, Any]:
        """计算汇总统计"""
        if not records:
            return {
                "total_count": 0,
                "total_deduction_amount": 0.0,
                "total_his_amount": 0.0,
                "total_amount_diff": 0.0,
                "avg_appeal_score": 0.0
            }

        total_count = len(records)
        total_deduction = sum(r.deduction_amount for r in records)
        total_his = sum(r.his_amount for r in records)
        total_diff = sum(r.amount_diff for r in records)
        avg_score = sum(r.appeal_score for r in records) / total_count

        return {
            "total_count": total_count,
            "total_deduction_amount": total_deduction,
            "total_his_amount": total_his,
            "total_amount_diff": total_diff,
            "avg_appeal_score": avg_score
        }

    def _calculate_score_distribution(self, records: List[DifferenceRecord]) -> Dict[str, int]:
        """计算申诉评分分布"""
        distribution = {
            "0-20": 0,
            "20-40": 0,
            "40-60": 0,
            "60-80": 0,
            "80-100": 0
        }

        for record in records:
            score = record.appeal_score
            if score < 20:
                distribution["0-20"] += 1
            elif score < 40:
                distribution["20-40"] += 1
            elif score < 60:
                distribution["40-60"] += 1
            elif score < 80:
                distribution["60-80"] += 1
            else:
                distribution["80-100"] += 1

        return distribution

    def _calculate_department_distribution(self, records: List[DifferenceRecord]) -> Dict[str, int]:
        """计算科室分布"""
        distribution: Dict[str, int] = {}

        for record in records:
            dept = self._get_department(record)
            distribution[dept] = distribution.get(dept, 0) + 1

        return distribution

    def _calculate_diff_type_distribution(self, records: List[DifferenceRecord]) -> Dict[str, int]:
        """计算差异类型分布"""
        distribution: Dict[str, int] = {}

        for record in records:
            diff_type = record.difference_type.value if record.difference_type else "未知"
            distribution[diff_type] = distribution.get(diff_type, 0) + 1

        return distribution

    def _get_appeal_level(self, score: int) -> AppealLevel:
        """根据评分获取申诉级别"""
        if score >= 70:
            return AppealLevel.HIGH
        elif score >= 40:
            return AppealLevel.MEDIUM
        else:
            return AppealLevel.LOW

    def _get_patient_name(self, record: DifferenceRecord) -> str:
        """获取患者姓名"""
        if record.deduction_item:
            return record.deduction_item.patient_name
        elif record.his_record:
            return record.his_record.patient_name
        return ""

    def _get_item_name(self, record: DifferenceRecord) -> str:
        """获取项目名称"""
        if record.deduction_item:
            return record.deduction_item.item_name
        elif record.his_record:
            return record.his_record.item_name
        return ""

    def _get_department(self, record: DifferenceRecord) -> str:
        """获取科室"""
        if record.deduction_item:
            return record.deduction_item.department or "未知"
        elif record.his_record:
            return record.his_record.department or "未知"
        return "未知"

    def _get_deduction_reason(self, record: DifferenceRecord) -> str:
        """获取扣款原因"""
        if record.deduction_item:
            return record.deduction_item.deduction_reason_desc or ""
        return ""

    def generate_chart_json(self, records: List[DifferenceRecord]) -> str:
        """
        生成图表数据的 JSON 格式（供前端使用）

        Args:
            records: 差异记录列表

        Returns:
            JSON 格式的图表数据
        """
        data = {
            "score_distribution": self._calculate_score_distribution(records),
            "department_distribution": self._calculate_department_distribution(records),
            "diff_type_distribution": self._calculate_diff_type_distribution(records)
        }
        return json.dumps(data, ensure_ascii=False, indent=2)


def generate_html_report(records: List[DifferenceRecord],
                          output_path: str,
                          template_dir: Optional[str] = None) -> str:
    """
    便捷函数：生成 HTML 报告

    Args:
        records: 差异记录列表
        output_path: 输出文件路径
        template_dir: 模板目录

    Returns:
        生成的报告文件路径
    """
    generator = HtmlReportGenerator(template_dir)
    return generator.generate_report(records, output_path)