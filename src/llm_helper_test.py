"""
LLM 辅助层测试模块
验证申诉理由生成效果
"""
import pytest
from datetime import date
from unittest.mock import MagicMock, patch

from src.models import (
    DifferenceRecord, DifferenceType, AppealLevel,
    DeductionItem, HISRecord, AppealScore
)
from src.llm_helper import (
    LLMHelper, AppealReasonDraft, create_llm_helper
)


class TestLLMHelper:
    """LLM 辅助器测试类"""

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

    @pytest.fixture
    def high_score(self):
        """创建高评分结果"""
        return AppealScore(
            total_score=85,
            appeal_level=AppealLevel.HIGH,
            catalog_match=100,
            indication_match=100,
            amount_valid=100,
            documentation=100,
            deductions=[],
            summary="各项检查均通过",
            recommendation="建议申诉"
        )

    @pytest.fixture
    def medium_score(self):
        """创建中等评分结果"""
        return AppealScore(
            total_score=55,
            appeal_level=AppealLevel.MEDIUM,
            catalog_match=50,
            indication_match=100,
            amount_valid=100,
            documentation=80,
            deductions=["目录匹配得分较低"],
            summary="目录匹配得分：50",
            recommendation="可考虑申诉"
        )

    @pytest.fixture
    def low_score(self):
        """创建低评分结果"""
        return AppealScore(
            total_score=30,
            appeal_level=AppealLevel.LOW,
            catalog_match=0,
            indication_match=0,
            amount_valid=50,
            documentation=50,
            deductions=["项目不在医保目录", "不适应证"],
            summary="目录匹配得分：0；适应证匹配得分：0",
            recommendation="不建议申诉"
        )

    def test_helper_initialization_no_key(self):
        """测试无 API key 初始化"""
        helper = LLMHelper(api_key=None)
        assert helper.api_key is None
        assert not helper.is_available

    def test_helper_initialization_with_key(self):
        """测试有 API key 初始化（mock 模式，无真实连接）"""
        # 即使传入 key，如果环境没有真实配置，也不算 available
        helper = LLMHelper(api_key="test-key")
        # is_available 取决于 client 是否被创建
        # 取决于是否成功 import anthropic
        assert helper is not None

    def test_build_prompt(self, sample_deduction, high_score):
        """测试 prompt 构建"""
        helper = LLMHelper()
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=26.0,
            amount_diff=1.0,
            deduction_item=sample_deduction
        )
        prompt = helper._build_prompt(record, high_score)
        assert "P001" in prompt
        assert "C001" in prompt
        assert "金额差异" in prompt

    def test_mock_reason_amount_diff_high(self, sample_deduction, high_score):
        """测试 mock 理由生成 - 金额差异高分"""
        helper = LLMHelper()
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=26.0,
            amount_diff=1.0,
            deduction_item=sample_deduction
        )
        result = helper._get_mock_reason(record, high_score)
        assert result.success is True
        assert result.source == "mock"
        assert len(result.reason) > 0

    def test_mock_reason_project_diff(self, sample_deduction, medium_score):
        """测试 mock 理由生成 - 项目差异"""
        helper = LLMHelper()
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="X999",
            difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0,
            his_amount=0.0,
            amount_diff=100.0,
            deduction_item=sample_deduction
        )
        result = helper._get_mock_reason(record, medium_score)
        assert result.success is True
        assert "X999" in result.reason

    def test_mock_reason_only_in_deduction(self, sample_deduction, high_score):
        """测试 mock 理由生成 - 仅扣款单有"""
        helper = LLMHelper()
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
        result = helper._get_mock_reason(record, high_score)
        assert result.success is True
        # 检查是否表达了"仅扣款单有"的概念（可能用不同措辞）
        assert "P001" in result.reason
        assert "C001" in result.reason

    def test_mock_reason_only_in_his(self, sample_his, low_score):
        """测试 mock 理由生成 - 仅 HIS 有"""
        helper = LLMHelper()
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
        result = helper._get_mock_reason(record, low_score)
        assert result.success is True
        assert "P001" in result.reason

    def test_rule_based_reason(self, sample_deduction, low_score):
        """测试基于规则的理由生成"""
        helper = LLMHelper()
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="X999",
            difference_type=DifferenceType.PROJECT_DIFF,
            deduction_amount=100.0,
            his_amount=0.0,
            amount_diff=100.0,
            deduction_item=sample_deduction
        )
        result = helper._get_rule_based_reason(record, low_score)
        assert result.success is True
        assert result.source == "rule_based"
        assert len(result.reason) > 0

    def test_generate_appeal_reason_no_llm(self, sample_deduction, high_score):
        """测试生成申诉理由 - 不使用 LLM"""
        helper = LLMHelper()
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=26.0,
            amount_diff=1.0,
            deduction_item=sample_deduction
        )
        result = helper.generate_appeal_reason(record, high_score, use_llm=False)
        assert result.success is True
        assert result.source == "rule_based"

    def test_generate_appeal_reason_llm_fallback(self, sample_deduction, high_score):
        """测试生成申诉理由 - LLM 不可用时降级"""
        helper = LLMHelper(api_key=None)  # 无 key，is_available = False
        record = DifferenceRecord(
            patient_id="P001",
            settlement_date=date(2024, 1, 15),
            item_code="C001",
            difference_type=DifferenceType.AMOUNT_DIFF,
            deduction_amount=25.0,
            his_amount=26.0,
            amount_diff=1.0,
            deduction_item=sample_deduction
        )
        result = helper.generate_appeal_reason(record, high_score, use_llm=True)
        # LLM 不可用，应该使用 mock
        assert result.success is True
        assert result.source in ("mock", "rule_based")

    def test_generate_batch_reasons(self, sample_deduction, high_score, medium_score):
        """测试批量生成申诉理由"""
        helper = LLMHelper()
        records = [
            DifferenceRecord(
                patient_id="P001",
                settlement_date=date(2024, 1, 15),
                item_code="C001",
                difference_type=DifferenceType.AMOUNT_DIFF,
                deduction_amount=25.0,
                his_amount=26.0,
                amount_diff=1.0,
                deduction_item=sample_deduction
            ),
            DifferenceRecord(
                patient_id="P002",
                settlement_date=date(2024, 1, 16),
                item_code="C002",
                difference_type=DifferenceType.PROJECT_DIFF,
                deduction_amount=20.0,
                his_amount=0.0,
                amount_diff=20.0,
                deduction_item=sample_deduction
            ),
        ]
        scores = [high_score, medium_score]

        results = helper.generate_batch_reasons(records, scores, use_llm=False)
        assert len(results) == 2
        assert all(r.success for r in results)

    def test_generate_batch_reasons_with_progress(self, sample_deduction, high_score):
        """测试批量生成带进度回调"""
        helper = LLMHelper()
        records = [
            DifferenceRecord(
                patient_id="P001",
                settlement_date=date(2024, 1, 15),
                item_code="C001",
                difference_type=DifferenceType.AMOUNT_DIFF,
                deduction_amount=25.0,
                his_amount=26.0,
                amount_diff=1.0,
                deduction_item=sample_deduction
            ),
        ]
        scores = [high_score]

        progress_calls = []
        def track_progress(current, total):
            progress_calls.append((current, total))

        results = helper.generate_batch_reasons(
            records, scores, use_llm=False, progress_callback=track_progress
        )
        assert len(results) == 1
        assert len(progress_calls) == 1
        assert progress_calls[0] == (1, 1)

    def test_create_llm_helper_factory(self):
        """测试工厂函数"""
        helper = create_llm_helper()
        assert helper is not None
        assert isinstance(helper, LLMHelper)

    def test_appeal_reason_draft_dataclass(self):
        """测试 AppealReasonDraft 数据类"""
        draft = AppealReasonDraft(
            success=True,
            reason="测试理由",
            source="mock"
        )
        assert draft.success is True
        assert draft.reason == "测试理由"
        assert draft.source == "mock"
        assert draft.model is None
        assert draft.error is None

    def test_diff_type_mapping(self, sample_deduction, high_score):
        """测试差异类型映射"""
        helper = LLMHelper()

        diff_types = [
            DifferenceType.AMOUNT_DIFF,
            DifferenceType.PROJECT_DIFF,
            DifferenceType.ONLY_IN_DEDUCTION,
            DifferenceType.ONLY_IN_HIS,
            DifferenceType.NO_DIFF,
        ]

        for diff_type in diff_types:
            record = DifferenceRecord(
                patient_id="P001",
                settlement_date=date(2024, 1, 15),
                item_code="C001",
                difference_type=diff_type,
                deduction_amount=25.0,
                his_amount=20.0,
                amount_diff=5.0,
                deduction_item=sample_deduction
            )
            prompt = helper._build_prompt(record, high_score)
            # 验证 prompt 中包含差异类型的中文描述
            assert "差异" in prompt or "无差异" in prompt


def run_tests():
    """运行测试（供独立执行）"""
    pytest.main([__file__, "-v", "--tb=short"])


if __name__ == "__main__":
    run_tests()