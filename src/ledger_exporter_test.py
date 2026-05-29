"""
台账导出测试模块
验证 CSV 导出、筛选和排序功能
"""
import pytest
import csv
import tempfile
import os
from datetime import date

from src.models import (
    DifferenceRecord, DifferenceType, AppealLevel,
    DeductionItem, HISRecord
)
from src.ledger_exporter import LedgerExporter, ExportFilter, export_ledger


class TestLedgerExporter:
    """台账导出器测试类"""

    @pytest.fixture
    def sample_records(self):
        """创建示例差异记录"""
        records = []

        # 创建一些测试记录
        for i in range(5):
            deduction = DeductionItem(
                patient_id=f"P00{i+1}",
                patient_name=f"患者{i+1}",
                settlement_date=date(2024, 1, 15),
                settlement_amount=25.0 * (i + 1),
                item_code="C001",
                item_name="血常规检查",
                deduction_reason_code="001",
                deduction_reason_desc="项目符合适应证",
                ocr_confidence=0.95,
                hospital_code="H001",
                department="内科"
            )

            his = HISRecord(
                patient_id=f"P00{i+1}",
                patient_name=f"患者{i+1}",
                settlement_date=date(2024, 1, 15),
                settlement_amount=20.0 * (i + 1),
                item_code="C001",
                item_name="血常规检查",
                hospital_code="H001",
                department="内科"
            )

            diff_type = DifferenceType.AMOUNT_DIFF if i % 2 == 0 else DifferenceType.ONLY_IN_DEDUCTION
            record = DifferenceRecord(
                patient_id=f"P00{i+1}",
                settlement_date=date(2024, 1, 15),
                item_code="C001",
                difference_type=diff_type,
                deduction_amount=25.0 * (i + 1),
                his_amount=20.0 * (i + 1),
                amount_diff=5.0 * (i + 1),
                deduction_item=deduction if diff_type == DifferenceType.ONLY_IN_DEDUCTION else None,
                his_record=his,
                appeal_score=100 - (i * 15),  # 分数递减
                match_confidence=0.95
            )
            records.append(record)

        return records

    @pytest.fixture
    def exporter(self, sample_records):
        """创建导出器实例"""
        exp = LedgerExporter()
        exp.load_records(sample_records)
        return exp

    def test_load_records(self, exporter, sample_records):
        """测试加载记录"""
        assert exporter.records == sample_records
        assert len(exporter.records) == 5

    def test_filter_by_appeal_score_min(self, exporter):
        """测试按最小申诉评分筛选"""
        filter_cond = ExportFilter(appeal_score_min=70)
        filtered = exporter.filter_records(filter_cond)
        assert len(filtered) > 0
        for r in filtered:
            assert r.appeal_score >= 70

    def test_filter_by_appeal_score_max(self, exporter):
        """测试按最大申诉评分筛选"""
        filter_cond = ExportFilter(appeal_score_max=50)
        filtered = exporter.filter_records(filter_cond)
        for r in filtered:
            assert r.appeal_score <= 50

    def test_filter_by_score_range(self, exporter):
        """测试按评分范围筛选"""
        filter_cond = ExportFilter(appeal_score_min=40, appeal_score_max=80)
        filtered = exporter.filter_records(filter_cond)
        for r in filtered:
            assert 40 <= r.appeal_score <= 80

    def test_filter_by_date_range(self, exporter):
        """测试按日期范围筛选"""
        filter_cond = ExportFilter(date_min="2024-01-01", date_max="2024-12-31")
        filtered = exporter.filter_records(filter_cond)
        assert len(filtered) == len(exporter.records)  # 所有记录都在范围内

    def test_filter_by_difference_type(self, exporter):
        """测试按差异类型筛选"""
        filter_cond = ExportFilter(difference_types=[DifferenceType.AMOUNT_DIFF])
        filtered = exporter.filter_records(filter_cond)
        for r in filtered:
            assert r.difference_type == DifferenceType.AMOUNT_DIFF

    def test_filter_by_appeal_level(self, exporter):
        """测试按申诉级别筛选"""
        filter_cond = ExportFilter(appeal_levels=[AppealLevel.HIGH])
        filtered = exporter.filter_records(filter_cond)
        for r in filtered:
            assert r.appeal_score >= 70

    def test_sort_by_appeal_score_desc(self, exporter):
        """测试按申诉评分降序排序"""
        sorted_records = exporter.sort_records(
            exporter.records, sort_by="appeal_score", descending=True
        )
        for i in range(len(sorted_records) - 1):
            assert sorted_records[i].appeal_score >= sorted_records[i + 1].appeal_score

    def test_sort_by_appeal_score_asc(self, exporter):
        """测试按申诉评分升序排序"""
        sorted_records = exporter.sort_records(
            exporter.records, sort_by="appeal_score", descending=False
        )
        for i in range(len(sorted_records) - 1):
            assert sorted_records[i].appeal_score <= sorted_records[i + 1].appeal_score

    def test_sort_by_amount_diff(self, exporter):
        """测试按差异金额排序"""
        sorted_records = exporter.sort_records(
            exporter.records, sort_by="amount_diff", descending=True
        )
        for i in range(len(sorted_records) - 1):
            assert abs(sorted_records[i].amount_diff) >= abs(sorted_records[i + 1].amount_diff)

    def test_export_to_csv(self, exporter, sample_records):
        """测试 CSV 导出"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            count = exporter.export_to_csv(temp_path, sort_by="appeal_score", descending=True)
            assert count == len(sample_records)

            # 验证文件内容
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)

            # 检查表头
            assert rows[0] == LedgerExporter.CSV_HEADERS
            # 检查数据行数
            assert len(rows) == len(sample_records) + 1

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_export_with_filter(self, exporter):
        """测试带筛选条件的导出"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            filter_cond = ExportFilter(appeal_score_min=70)
            count = exporter.export_to_csv(
                temp_path, filter_cond=filter_cond, sort_by="appeal_score", descending=True
            )
            # 验证筛选条件生效
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)
            assert len(rows) - 1 == count  # 减去表头

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_export_sorted_by_amount(self, exporter):
        """测试按金额降序导出"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            count = exporter.export_to_csv(
                temp_path, sort_by="deduction_amount", descending=True
            )
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)

            # 第二行开始是数据，检查第一个金额是否大于等于第二个
            if len(rows) > 2:
                first_amount = float(rows[1][5])
                second_amount = float(rows[2][5])
                assert first_amount >= second_amount

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_get_summary_stats(self, exporter, sample_records):
        """测试汇总统计"""
        stats = exporter.get_summary_stats()
        assert stats["total_count"] == len(sample_records)
        assert stats["total_deduction_amount"] == sum(r.deduction_amount for r in sample_records)
        assert stats["total_his_amount"] == sum(r.his_amount for r in sample_records)
        assert stats["avg_appeal_score"] == sum(r.appeal_score for r in sample_records) / len(sample_records)
        assert len(stats["by_difference_type"]) > 0
        assert len(stats["by_appeal_level"]) > 0

    def test_get_summary_stats_empty(self):
        """测试空记录的汇总统计"""
        exporter = LedgerExporter()
        stats = exporter.get_summary_stats()
        assert stats["total_count"] == 0
        assert stats["total_deduction_amount"] == 0.0

    def test_apply_custom_filter(self, exporter):
        """测试自定义筛选函数"""
        # 筛选差异金额大于10的记录
        filtered = exporter.apply_filter(lambda r: abs(r.amount_diff) > 10.0)
        for r in filtered:
            assert abs(r.amount_diff) > 10.0

    def test_export_convenience_function(self, sample_records):
        """测试便捷导出函数"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            count = export_ledger(sample_records, temp_path)
            assert count == len(sample_records)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_empty_records_export(self):
        """测试空记录列表导出"""
        exporter = LedgerExporter()
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            count = exporter.export_to_csv(temp_path)
            assert count == 0
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)


def run_tests():
    """运行测试（供独立执行）"""
    pytest.main([__file__, "-v", "--tb=short"])


if __name__ == "__main__":
    run_tests()