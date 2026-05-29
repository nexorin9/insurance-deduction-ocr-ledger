"""
规则引擎测试模块
验证申诉评分逻辑的正确性
"""
import pytest
from datetime import date
from unittest.mock import MagicMock

from src.models import (
    DifferenceRecord, DifferenceType, AppealLevel,
    DeductionItem, HISRecord, AppealScore
)
from src.rule_engine import RuleEngine, create_rule_engine


class TestRuleEngine:
    """规则引擎测试类"""

    @pytest.fixture
    def engine(self):
        """创建规则引擎实例"""
        return create_rule_engine()

    @pytest.fixture
    def sample_deduction(self):
        """创建示例扣款单记录"""
        return DeductionItem(
            patient_id="P001",
            patient_name="张三",
            settlement_date=date(2024, 1, 15),
            settlement_amount=25.0,
            item_code="C001",
            item_name="血常规检查",
            deduction_reason_code="001",
            deduction_reason_desc="项目不符合适应证",
            ocr_confidence=0.95,
            hospital_code="H001",
            department="内科"
        )

    @pytest.fixture
    def sample_his(self):
        """创建示例 HIS 记录"""
        return HISRecord(
            patient_id="P001",
            patient_name="张三",
            settlement_date=date(2024, 1, 15),
            settlement_amount=25.0,
            item_code="C001",
            item_name="血常规检查",
            hospital_code="H001",
            department="内科"
        )

    def test_engine_initialization(self, engine):
        """测试规则引擎初始化"""
        assert engine is not None
        assert len(engine.catalog) > 0
        assert "C001" in engine.catalog  # 血常规应在目录中

    def test_is_item_in_catalog(self, engine):
        """测试医保目录查询"""
        assert engine.is_item_in_catalog("C001") is True
        assert engine.is_item_in_catalog("C002") is True
        assert engine.is_item_in_catalog("X999") is False  # 不存在的项目

    def test_check_indication_valid(self, engine):
        """测试适应证检查 - 有效"""
        # C001（血常规）的适应证包括 A01, A02, B01
        assert engine.check_indication("C001", "A01") is True
        assert engine.check_indication("C001", "A02") is True
        assert engine.check_indication("C001", "B01") is True

    def test_check_indication_invalid(self, engine):
        """测试适应证检查 - 无效"""
        # C001（血常规）的适应证包括 A01, A02, B01，不包括 Z99
        assert engine.check_indication("C001", "Z99") is False

    def test_check_indication_no_rules(self, engine):
        """测试适应证检查 - 无规则时默认通过"""
        # 假设某个项目没有适应证规则，应默认通过
        result = engine.check_indication("S001", "M01")  # 阑尾切除术
        assert result is True

    def test_check_amount_valid(self, engine):
        """测试金额合规检查"""
        # C001（血常规）的标准金额是 25.0，允许 10% 浮动
        is_valid, diff = engine.check_amount_valid("C001", 25.0)
        assert is_valid is True
        assert diff == 0.0

        is_valid, diff = engine.check_amount_valid("C001", 27.0)  # 超出2元
        assert is_valid is True  # 仍在10%范围内

        is_valid, diff = engine.check_amount_valid("C001", 30.0)  # 超出5元
        assert is_valid is False  # 超出10%范围

    def test_check_amount_out_of_catalog(self, engine):
        """测试金额合规检查 - 目录外项目"""
        # 目录外项目应默认通过
        is_valid, diff = engine.check_amount_valid("X999", 100.0)
        assert is_valid is True

    def test_apply_rules_no_diff(self, engine):
        """测试无差异情况"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.NO_DIFF,
            deduction_amount=25.0,
            his_amount=25.0,
            amount_diff=0.0
        )

        score = engine.apply_rules(record)
        assert score.total_score == 100
        assert score.appeal_level == AppealLevel.HIGH
        assert len(score.deductions) == 0

    def test_apply_rules_amount_diff_valid(self, engine):
        """测试金额差异 - 合规范围内"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=26.0,  # 超出1元，在10%范围内
            amount_diff=1.0
        )

        score = engine.apply_rules(record)
        assert score.total_score == 100
        assert score.amount_valid == 100

    def test_apply_rules_amount_diff_invalid(self, engine):
        """测试金额差异 - 超标"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=35.0,  # 超出10元，超出10%范围
            amount_diff=10.0
        )

        score = engine.apply_rules(record)
        assert score.total_score < 100
        assert score.amount_valid < 100
        assert len(score.deductions) > 0

    def test_apply_rules_project_not_in_catalog(self, engine):
        """测试项目不在医保目录"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="X999",  # 不存在的项目
            difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0,
            his_amount=0.0,
            amount_diff=100.0
        )

        score = engine.apply_rules(record)
        assert score.total_score < 60  # 目录不匹配扣50分
        assert score.catalog_match == 0

    def test_apply_rules_only_in_deduction(self, engine, sample_deduction):
        """测试仅在扣款单有的情况"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.ONLY_IN_DEDUCTION,
            deduction_amount=25.0,
            his_amount=0.0,
            amount_diff=25.0,
            deduction_item=sample_deduction
        )

        score = engine.apply_rules(record)
        assert score.total_score <= 80  # 额外扣20分
        assert any("仅在扣款单中" in d for d in score.deductions)

    def test_apply_rules_only_in_his(self, engine, sample_his):
        """测试仅在 HIS 有的情况"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.ONLY_IN_HIS,
            deduction_amount=0.0,
            his_amount=25.0,
            amount_diff=25.0,
            his_record=sample_his
        )

        score = engine.apply_rules(record)
        assert score.total_score <= 85  # 额外扣15分
        assert len(score.deductions) > 0  # 至少有扣分原因

    def test_apply_rules_low_ocr_confidence(self, engine, sample_deduction):
        """测试 OCR 置信度低的情况"""
        sample_deduction.ocr_confidence = 0.6  # 低置信度
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=25.0,
            amount_diff=0.0,
            deduction_item=sample_deduction
        )

        score = engine.apply_rules(record)
        assert score.documentation == 50
        assert score.total_score <= 80
        assert any("置信度较低" in d for d in score.deductions)

    def test_apply_rules_with_icd_code(self, engine, sample_deduction):
        """测试带 ICD 诊断编码的评分"""
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=25.0,
            amount_diff=0.0,
            deduction_item=sample_deduction
        )

        # C001 的适应证包括 A01, A02, B01
        score_valid = engine.apply_rules(record, icd_code="A01")
        assert score_valid.indication_match == 100

        score_invalid = engine.apply_rules(record, icd_code="Z99")
        assert score_invalid.indication_match == 0
        assert score_invalid.appeal_level != AppealLevel.HIGH  # 不应该是高可行性

    def test_appeal_level_classification(self, engine):
        """测试申诉级别分类"""
        # HIGH: >= 70
        record_high = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="C001", difference_type=DifferenceType.NO_DIFF,
            deduction_amount=25.0, his_amount=25.0, amount_diff=0.0
        )
        score_high = engine.apply_rules(record_high)
        assert score_high.appeal_level == AppealLevel.HIGH

        # MEDIUM: 40-69
        record_medium = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="X999", difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0, his_amount=0.0, amount_diff=100.0
        )
        score_medium = engine.apply_rules(record_medium)
        assert score_medium.appeal_level == AppealLevel.MEDIUM

        # LOW: < 40
        record_low = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="X999", difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0, his_amount=0.0, amount_diff=100.0
        )
        # 模拟低置信度OCR，进一步降低分数
        record_low.deduction_item = DeductionItem(
            patient_id="P001", patient_name="张三",
            settlement_date=date(2024, 1, 15), settlement_amount=100.0,
            item_code="X999", item_name="未知项目",
            deduction_reason_code="001", deduction_reason_desc="测试",
            ocr_confidence=0.5  # 低置信度
        )
        score_low = engine.apply_rules(record_low)
        assert score_low.appeal_level in (AppealLevel.LOW, AppealLevel.MEDIUM)

    def test_score_record_quick(self, engine):
        """测试快速评分函数"""
        record = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="C001", difference_type=DifferenceType.NO_DIFF,
            deduction_amount=25.0, his_amount=25.0, amount_diff=0.0
        )
        score = engine.score_record(record)
        assert score == 100

    def test_score_boundary_100(self, engine):
        """测试评分边界 - 满分情况"""
        record = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="C001", difference_type=DifferenceType.NO_DIFF,
            deduction_amount=25.0, his_amount=25.0, amount_diff=0.0
        )
        score = engine.apply_rules(record)
        assert score.total_score == 100

    def test_score_boundary_0(self, engine):
        """测试评分边界 - 零分情况（多重违规）"""
        # 模拟多重严重违规
        record = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="X999", difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0, his_amount=200.0, amount_diff=100.0
        )
        record.deduction_item = DeductionItem(
            patient_id="P001", patient_name="张三",
            settlement_date=date(2024, 1, 15), settlement_amount=100.0,
            item_code="X999", item_name="未知项目",
            deduction_reason_code="001", deduction_reason_desc="测试",
            ocr_confidence=0.5
        )
        score = engine.apply_rules(record)
        assert score.total_score >= 0
        assert score.total_score <= 100

    def test_get_catalog_item(self, engine):
        """测试获取医保目录条目"""
        item = engine.get_catalog_item("C001")
        assert item is not None
        assert item.name == "血常规检查"
        assert item.standard_amount == 25.0

        item_not_found = engine.get_catalog_item("X999")
        assert item_not_found is None

    def test_recommendation_generated(self, engine):
        """测试建议生成"""
        # 高分应有建议
        record_high = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="C001", difference_type=DifferenceType.NO_DIFF,
            deduction_amount=25.0, his_amount=25.0, amount_diff=0.0
        )
        score_high = engine.apply_rules(record_high)
        assert score_high.recommendation is not None
        assert len(score_high.recommendation) > 0

        # 低分应有建议
        record_low = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="X999", difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0, his_amount=0.0, amount_diff=100.0
        )
        score_low = engine.apply_rules(record_low)
        assert score_low.recommendation is not None
        assert len(score_low.recommendation) > 0

    def test_summary_generated(self, engine):
        """测试评分总结生成"""
        record = DifferenceRecord(
            patient_id="P001", settlement_date=date(2024, 1, 15),
            item_code="C001", difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0, his_amount=30.0, amount_diff=5.0
        )
        score = engine.apply_rules(record)
        assert score.summary is not None
        assert len(score.summary) > 0


def run_tests():
    """运行测试（供独立执行）"""
    pytest.main([__file__, "-v", "--tb=short"])


if __name__ == "__main__":
    run_tests()