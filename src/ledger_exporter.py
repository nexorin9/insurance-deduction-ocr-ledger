"""
台账导出模块
将异议台账导出为 CSV 格式，支持筛选和排序
"""
import csv
from pathlib import Path
from typing import List, Optional, Callable
from dataclasses import dataclass

from src.models import DifferenceRecord, DifferenceType, AppealLevel
from src.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ExportFilter:
    """导出筛选条件"""
    department: Optional[str] = None              # 按科室筛选
    appeal_score_min: Optional[int] = None         # 最小申诉评分
    appeal_score_max: Optional[int] = None         # 最大申诉评分
    date_min: Optional[str] = None                  # 最早日期 (YYYY-MM-DD)
    date_max: Optional[str] = None                 # 最晚日期 (YYYY-MM-DD)
    difference_types: Optional[List[DifferenceType]] = None  # 差异类型列表
    appeal_levels: Optional[List[AppealLevel]] = None        # 申诉级别列表


class LedgerExporter:
    """台账导出器"""

    # CSV 表头
    CSV_HEADERS = [
        "患者ID",
        "患者姓名",
        "结算日期",
        "项目编码",
        "项目名称",
        "扣款单金额",
        "HIS金额",
        "差异金额",
        "差异类型",
        "申诉评分",
        "申诉级别",
        "申诉理由",
        "扣款原因",
        "匹配置信度",
        "备注"
    ]

    def __init__(self):
        self.records: List[DifferenceRecord] = []

    def load_records(self, records: List[DifferenceRecord]) -> None:
        """加载差异记录列表"""
        self.records = records
        logger.info(f"已加载 {len(records)} 条差异记录")

    def apply_filter(self, filter_func: Callable[[DifferenceRecord], bool]) -> List[DifferenceRecord]:
        """应用自定义筛选函数"""
        return [r for r in self.records if filter_func(r)]

    def filter_records(self, export_filter: ExportFilter) -> List[DifferenceRecord]:
        """
        根据筛选条件过滤记录

        Args:
            export_filter: 筛选条件

        Returns:
            过滤后的记录列表
        """
        filtered = self.records

        # 按科室筛选
        if export_filter.department:
            filtered = [
                r for r in filtered
                if (r.deduction_item and r.deduction_item.department == export_filter.department)
                or (r.his_record and r.his_record.department == export_filter.department)
            ]

        # 按申诉评分筛选
        if export_filter.appeal_score_min is not None:
            filtered = [r for r in filtered if r.appeal_score >= export_filter.appeal_score_min]

        if export_filter.appeal_score_max is not None:
            filtered = [r for r in filtered if r.appeal_score <= export_filter.appeal_score_max]

        # 按日期范围筛选
        if export_filter.date_min:
            from datetime import date
            min_date = date.fromisoformat(export_filter.date_min)
            filtered = [r for r in filtered if r.settlement_date >= min_date]

        if export_filter.date_max:
            from datetime import date
            max_date = date.fromisoformat(export_filter.date_max)
            filtered = [r for r in filtered if r.settlement_date <= max_date]

        # 按差异类型筛选
        if export_filter.difference_types:
            filtered = [r for r in filtered if r.difference_type in export_filter.difference_types]

        # 按申诉级别筛选
        if export_filter.appeal_levels:
            filtered = [r for r in filtered if self._get_appeal_level(r.appeal_score) in export_filter.appeal_levels]

        logger.info(f"筛选后剩余 {len(filtered)} 条记录")
        return filtered

    def _get_appeal_level(self, score: int) -> AppealLevel:
        """根据评分获取申诉级别"""
        if score >= 70:
            return AppealLevel.HIGH
        elif score >= 40:
            return AppealLevel.MEDIUM
        else:
            return AppealLevel.LOW

    def sort_records(self, records: List[DifferenceRecord],
                     sort_by: str = "appeal_score",
                     descending: bool = True) -> List[DifferenceRecord]:
        """
        对记录排序

        Args:
            records: 记录列表
            sort_by: 排序字段 (appeal_score / amount_diff / settlement_date)
            descending: 是否降序

        Returns:
            排序后的记录列表
        """
        if sort_by == "appeal_score":
            key_func = lambda r: r.appeal_score
        elif sort_by == "amount_diff":
            key_func = lambda r: abs(r.amount_diff)
        elif sort_by == "settlement_date":
            key_func = lambda r: r.settlement_date
        elif sort_by == "deduction_amount":
            key_func = lambda r: r.deduction_amount
        elif sort_by == "his_amount":
            key_func = lambda r: r.his_amount
        else:
            key_func = lambda r: r.appeal_score

        return sorted(records, key=key_func, reverse=descending)

    def export_to_csv(self, file_path: str,
                     filter_cond: Optional[ExportFilter] = None,
                     sort_by: str = "appeal_score",
                     descending: bool = True) -> int:
        """
        导出为 CSV 文件

        Args:
            file_path: 输出文件路径
            filter_cond: 筛选条件（可选）
            sort_by: 排序字段
            descending: 是否降序

        Returns:
            导出的记录数
        """
        records_to_export = self.records
        if filter_cond:
            records_to_export = self.filter_records(filter_cond)

        records_to_export = self.sort_records(records_to_export, sort_by, descending)

        with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(self.CSV_HEADERS)

            for record in records_to_export:
                writer.writerow(self._record_to_row(record))

        logger.info(f"已导出 {len(records_to_export)} 条记录到 {file_path}")
        return len(records_to_export)

    def _record_to_row(self, record: DifferenceRecord) -> List[str]:
        """将记录转换为 CSV 行"""
        return [
            record.patient_id,
            self._get_patient_name(record),
            record.settlement_date.isoformat() if record.settlement_date else "",
            record.item_code,
            self._get_item_name(record),
            f"{record.deduction_amount:.2f}",
            f"{record.his_amount:.2f}",
            f"{record.amount_diff:.2f}",
            record.difference_type.value if record.difference_type else "",
            str(record.appeal_score),
            self._get_appeal_level(record.appeal_score).value,
            record.appeal_reason,
            self._get_deduction_reason(record),
            f"{record.match_confidence:.2f}",
            record.notes
        ]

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

    def _get_deduction_reason(self, record: DifferenceRecord) -> str:
        """获取扣款原因"""
        if record.deduction_item:
            return record.deduction_item.deduction_reason_desc
        return ""

    def get_summary_stats(self, records: Optional[List[DifferenceRecord]] = None) -> dict:
        """
        获取汇总统计数据

        Args:
            records: 要统计的记录（默认为全部）

        Returns:
            统计结果字典
        """
        if records is None:
            records = self.records

        total_count = len(records)
        if total_count == 0:
            return {
                "total_count": 0,
                "total_deduction_amount": 0.0,
                "total_his_amount": 0.0,
                "total_amount_diff": 0.0,
                "avg_appeal_score": 0.0,
                "by_difference_type": {},
                "by_appeal_level": {}
            }

        total_deduction = sum(r.deduction_amount for r in records)
        total_his = sum(r.his_amount for r in records)
        total_diff = sum(r.amount_diff for r in records)
        avg_score = sum(r.appeal_score for r in records) / total_count

        by_diff_type = {}
        for r in records:
            diff_type = r.difference_type.value if r.difference_type else "未知"
            by_diff_type[diff_type] = by_diff_type.get(diff_type, 0) + 1

        by_appeal_level = {}
        for r in records:
            level = self._get_appeal_level(r.appeal_score).value
            by_appeal_level[level] = by_appeal_level.get(level, 0) + 1

        return {
            "total_count": total_count,
            "total_deduction_amount": total_deduction,
            "total_his_amount": total_his,
            "total_amount_diff": total_diff,
            "avg_appeal_score": avg_score,
            "by_difference_type": by_diff_type,
            "by_appeal_level": by_appeal_level
        }


def export_ledger(records: List[DifferenceRecord],
                  output_path: str,
                  filter_cond: Optional[ExportFilter] = None,
                  sort_by: str = "appeal_score",
                  descending: bool = True) -> int:
    """
    便捷函数：导出异议台账

    Args:
        records: 差异记录列表
        output_path: 输出文件路径
        filter_cond: 筛选条件
        sort_by: 排序字段
        descending: 是否降序

    Returns:
        导出的记录数
    """
    exporter = LedgerExporter()
    exporter.load_records(records)
    return exporter.export_to_csv(output_path, filter_cond, sort_by, descending)