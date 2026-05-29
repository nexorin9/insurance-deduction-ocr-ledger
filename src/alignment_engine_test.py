"""
对齐引擎测试
"""
import pytest
from datetime import date

from alignment_engine import AlignmentEngine, AlignmentConfig, align_deductions
from models import DeductionItem, HISRecord, DifferenceRecord, DifferenceType


class TestAlignmentEngine:
    """对齐引擎测试"""

    def test_exact_match(self):
        """测试精确匹配（患者ID + 日期 + 项目编码）"""
        engine = AlignmentEngine()

        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=140.0,
                item_code="310001",
                item_name="一般医疗服务"
            )
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.AMOUNT_DIFF
        assert results[0].amount_diff == 10.0
        assert results[0].match_confidence == 1.0

    def test_no_diff_exact_match(self):
        """测试无差异的精确匹配"""
        engine = AlignmentEngine()

        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务"
            )
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.NO_DIFF
        assert results[0].amount_diff == 0.0

    def test_only_in_deduction(self):
        """测试仅在扣款单中的记录"""
        engine = AlignmentEngine()

        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = []  # 没有 HIS 记录

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.ONLY_IN_DEDUCTION
        assert results[0].deduction_amount == 150.0
        assert results[0].his_amount == 0.0

    def test_only_in_his(self):
        """测试仅在 HIS 中的记录"""
        engine = AlignmentEngine()

        deductions = []

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务"
            )
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.ONLY_IN_HIS
        assert results[0].deduction_amount == 0.0
        assert results[0].his_amount == 150.0

    def test_fuzzy_match_date_tolerance(self):
        """测试模糊匹配：日期容差"""
        engine = AlignmentEngine(AlignmentConfig(date_tolerance_days=3))

        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 18),  # 扣款单日期
                settlement_amount=150.0,
                item_code="310001",
                item_name="一般医疗服务",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),  # HIS 日期（差3天）
                settlement_amount=140.0,
                item_code="310001",
                item_name="一般医疗服务"
            )
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.AMOUNT_DIFF
        assert results[0].match_confidence < 1.0  # 不是精确匹配

    def test_fuzzy_match_name_similarity(self):
        """测试模糊匹配：名称相似度"""
        engine = AlignmentEngine(AlignmentConfig(fuzzy_name_threshold=0.6))

        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=150.0,
                item_code="",  # 项目编码不同
                item_name="一般医疗服务项目",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="张三",
                settlement_date=date(2024, 1, 15),
                settlement_amount=140.0,
                item_code="310002",  # 项目编码不同
                item_name="一般医疗服务"  # 名称相似
            )
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 1
        # 应该通过名称相似度匹配上
        assert results[0].difference_type == DifferenceType.AMOUNT_DIFF

    def test_multiple_deductions_multiple_his(self):
        """测试多对多匹配"""
        engine = AlignmentEngine()

        deductions = [
            DeductionItem(patient_id="P001", patient_name="张三",
                         settlement_date=date(2024, 1, 15), settlement_amount=100.0,
                         item_code="310001", item_name="服务A",
                         deduction_reason_code="R001", deduction_reason_desc="适应证不符"),
            DeductionItem(patient_id="P002", patient_name="李四",
                         settlement_date=date(2024, 1, 16), settlement_amount=200.0,
                         item_code="310002", item_name="服务B",
                         deduction_reason_code="R001", deduction_reason_desc="适应证不符"),
        ]

        his_records = [
            HISRecord(patient_id="P001", patient_name="张三",
                     settlement_date=date(2024, 1, 15), settlement_amount=100.0,
                     item_code="310001", item_name="服务A"),
            HISRecord(patient_id="P003", patient_name="王五",
                     settlement_date=date(2024, 1, 17), settlement_amount=300.0,
                     item_code="310003", item_name="服务C"),
        ]

        results = engine.align(deductions, his_records)

        assert len(results) == 3
        # P001 精确匹配
        # P002 仅在扣款单
        # P003 仅在 HIS

    def test_name_similarity_calculation(self):
        """测试名称相似度计算"""
        engine = AlignmentEngine()

        # 相同名称
        sim = engine._calculate_name_similarity("一般医疗服务", "一般医疗服务")
        assert sim == 1.0

        # 部分重叠
        sim = engine._calculate_name_similarity("一般医疗服务", "医疗服务")
        assert sim > 0.3

        # 不同名称
        sim = engine._calculate_name_similarity("一般医疗服务", "检查费用")
        assert sim < 0.5


class TestAlignDeductionsFunction:
    """align_deductions 便捷函数测试"""

    def test_basic_usage(self):
        """基本用法"""
        deductions = [
            DeductionItem(
                patient_id="P001",
                patient_name="测试",
                settlement_date=date(2024, 1, 15),
                settlement_amount=100.0,
                item_code="310001",
                item_name="测试服务",
                deduction_reason_code="R001",
                deduction_reason_desc="项目适应证不符"
            )
        ]

        his_records = [
            HISRecord(
                patient_id="P001",
                patient_name="测试",
                settlement_date=date(2024, 1, 15),
                settlement_amount=100.0,
                item_code="310001",
                item_name="测试服务"
            )
        ]

        results = align_deductions(deductions, his_records)
        assert len(results) == 1
        assert results[0].difference_type == DifferenceType.NO_DIFF


if __name__ == '__main__':
    pytest.main([__file__, '-v'])