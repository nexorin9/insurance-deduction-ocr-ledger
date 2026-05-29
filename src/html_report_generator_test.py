"""
HTML 报告生成器测试模块
验证 HTML 报告生成、图表数据生成功能
"""
import pytest
import tempfile
import os
from datetime import date
from pathlib import Path

from src.models import (
    DifferenceRecord, DifferenceType, AppealLevel,
    DeductionItem, HISRecord
)
from src.html_report_generator import HtmlReportGenerator, generate_html_report


class TestHtmlReportGenerator:
    """HTML 报告生成器测试类"""

    @pytest.fixture
    def sample_records(self):
        """创建示例差异记录"""
        records = []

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
                appeal_score=100 - (i * 15),
                match_confidence=0.95
            )
            records.append(record)

        return records

    @pytest.fixture
    def generator(self):
        """创建报告生成器实例"""
        return HtmlReportGenerator()

    def test_generate_report(self, generator, sample_records):
        """测试 HTML 报告生成"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.html', encoding='utf-8') as f:
            temp_path = f.name

        try:
            result_path = generator.generate_report(sample_records, temp_path)
            assert result_path == temp_path
            assert os.path.exists(temp_path)

            # 验证文件内容
            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 检查关键元素
            assert "医保扣款异议台账报告" in content
            assert "总记录数" in content
            # 科室信息在 JavaScript 图表数据中
            assert "departmentData" in content or "内科" in content

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_generate_report_with_empty_records(self, generator):
        """测试空记录生成报告"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.html', encoding='utf-8') as f:
            temp_path = f.name

        try:
            result_path = generator.generate_report([], temp_path)
            assert result_path == temp_path
            assert os.path.exists(temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # 空记录时仍应生成报告框架
            assert "医保扣款异议台账报告" in content

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_chart_json_generation(self, generator, sample_records):
        """测试图表 JSON 生成"""
        json_data = generator.generate_chart_json(sample_records)
        assert json_data

        import json
        data = json.loads(json_data)
        assert "score_distribution" in data
        assert "department_distribution" in data
        assert "diff_type_distribution" in data

    def test_score_distribution_calculation(self, generator, sample_records):
        """测试评分分布计算"""
        distribution = generator._calculate_score_distribution(sample_records)
        assert isinstance(distribution, dict)
        assert len(distribution) == 5  # 5 个区间

        # 验证分数区间
        assert "0-20" in distribution
        assert "80-100" in distribution

        # 验证总数匹配
        total = sum(distribution.values())
        assert total == len(sample_records)

    def test_department_distribution_calculation(self, generator, sample_records):
        """测试科室分布计算"""
        distribution = generator._calculate_department_distribution(sample_records)
        assert isinstance(distribution, dict)
        # 所有记录都是内科
        assert "内科" in distribution

    def test_summary_calculation(self, generator, sample_records):
        """测试汇总统计计算"""
        summary = generator._calculate_summary(sample_records)
        assert summary["total_count"] == len(sample_records)
        assert summary["total_deduction_amount"] == sum(r.deduction_amount for r in sample_records)
        assert summary["avg_appeal_score"] > 0

    def test_summary_calculation_empty(self, generator):
        """测试空记录的汇总统计"""
        summary = generator._calculate_summary([])
        assert summary["total_count"] == 0
        assert summary["total_deduction_amount"] == 0.0

    def test_convenience_function(self, sample_records):
        """测试便捷函数"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.html', encoding='utf-8') as f:
            temp_path = f.name

        try:
            result_path = generate_html_report(sample_records, temp_path)
            assert result_path == temp_path
            assert os.path.exists(temp_path)

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_appeal_level_assignment(self, generator):
        """测试申诉级别判定"""
        assert generator._get_appeal_level(85) == AppealLevel.HIGH
        assert generator._get_appeal_level(70) == AppealLevel.HIGH
        assert generator._get_appeal_level(69) == AppealLevel.MEDIUM
        assert generator._get_appeal_level(40) == AppealLevel.MEDIUM
        assert generator._get_appeal_level(39) == AppealLevel.LOW


def run_tests():
    """运行测试（供独立执行）"""
    pytest.main([__file__, "-v", "--tb=short"])


if __name__ == "__main__":
    run_tests()