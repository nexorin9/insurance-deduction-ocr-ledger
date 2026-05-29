"""
LLM 辅助层模块
为高可行性申诉生成自然语言申诉理由草稿
支持 Anthropic API 调用和 mock 模式
"""
import os
import json
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

# 可选的 Anthropic SDK 导入
try:
    from anthropic import Anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

from src.models import AppealScore, DifferenceRecord, DifferenceType


@dataclass
class AppealReasonDraft:
    """申诉理由草稿"""
    success: bool                    # 是否成功生成
    reason: str                      # 申诉理由
    source: str                       # 来源（"llm" / "mock" / "rule_based"）
    model: Optional[str] = None       # 使用的模型
    error: Optional[str] = None       # 错误信息（如有）


class LLMHelper:
    """LLM 辅助生成器"""

    # 默认 prompt 模板
    DEFAULT_PROMPT_TEMPLATE = """你是一名医保申诉专員，擅长撰写清晰、专业的医保申诉材料。

给定以下申诉评分信息，生成一份专业的申诉理由草稿：

## 差异记录信息
- 患者ID：{patient_id}
- 结算日期：{settlement_date}
- 项目编码：{item_code}
- 差异类型：{difference_type}
- 扣款单金额：{deduction_amount}元
- HIS金额：{his_amount}元
- 金额差异：{amount_diff}元

## 申诉评分详情
- 申诉评分：{total_score}分
- 申诉级别：{appeal_level}
- 目录匹配得分：{catalog_match}
- 适应证匹配得分：{indication_match}
- 金额合规得分：{amount_valid}
- 文档完整得分：{documentation}

## 扣分原因
{deductions}

## 评分总结
{summary}

## 建议
{recommendation}

请生成一份专业、客观的申诉理由，着重强调有利因素，避免使用攻击性语言。
回复格式：只需要返回申诉理由正文，不需要其他说明。
"""

    def __init__(self, api_key: Optional[str] = None, model: str = "claude-sonnet-4-20250514"):
        """
        初始化 LLM 辅助器

        Args:
            api_key: Anthropic API key（若为 None 则使用环境变量 ANTHROPIC_API_KEY）
            model: 使用的模型名称
        """
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model = model
        self.client: Optional[Any] = None

        if self.api_key and HAS_ANTHROPIC:
            self.client = Anthropic(api_key=self.api_key)

    @property
    def is_available(self) -> bool:
        """检查 LLM 是否可用"""
        return self.client is not None

    def _build_prompt(self, record: DifferenceRecord, score: AppealScore) -> str:
        """构建 prompt"""
        # 将差异类型转换为中文
        diff_type_map = {
            DifferenceType.AMOUNT_DIFF: "金额差异",
            DifferenceType.PROJECT_DIFF: "项目差异",
            DifferenceType.ONLY_IN_DEDUCTION: "仅扣款单有",
            DifferenceType.ONLY_IN_HIS: "仅HIS有",
            DifferenceType.NO_DIFF: "无差异",
        }

        # 构建扣分原因字符串
        deductions_str = "\n".join(f"- {d}" for d in score.deductions) if score.deductions else "无"

        # 格式化金额
        deduction_amount = record.deduction_amount if record.deduction_amount else 0.0
        his_amount = record.his_amount if record.his_amount else 0.0
        amount_diff = record.amount_diff if record.amount_diff else 0.0

        return self.DEFAULT_PROMPT_TEMPLATE.format(
            patient_id=record.patient_id,
            settlement_date=record.settlement_date,
            item_code=record.item_code,
            difference_type=diff_type_map.get(record.difference_type, str(record.difference_type)),
            deduction_amount=deduction_amount,
            his_amount=his_amount,
            amount_diff=amount_diff,
            total_score=score.total_score,
            appeal_level=score.appeal_level.value if hasattr(score.appeal_level, 'value') else str(score.appeal_level),
            catalog_match=score.catalog_match,
            indication_match=score.indication_match,
            amount_valid=score.amount_valid,
            documentation=score.documentation,
            deductions=deductions_str,
            summary=score.summary,
            recommendation=score.recommendation
        )

    def _call_llm(self, prompt: str) -> AppealReasonDraft:
        """调用 LLM API"""
        if not self.client:
            return AppealReasonDraft(
                success=False,
                reason="",
                source="llm",
                error="LLM client not initialized"
            )

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            return AppealReasonDraft(
                success=True,
                reason=response.content[0].text,
                source="llm",
                model=self.model
            )
        except Exception as e:
            return AppealReasonDraft(
                success=False,
                reason="",
                source="llm",
                error=str(e)
            )

    def _get_mock_reason(self, record: DifferenceRecord, score: AppealScore) -> AppealReasonDraft:
        """获取 mock 模式的理由草稿"""
        # 根据差异类型和评分生成预设理由
        diff_type = record.difference_type
        total_score = score.total_score

        if diff_type == DifferenceType.AMOUNT_DIFF:
            if total_score >= 80:
                reason = f"申请人对扣款金额存在异议。经核对该笔费用明细，项目编码{record.item_code}在医保目录内对应标准金额与实际扣款金额差异为{record.amount_diff}元，在允许浮动范围内，建议重新核实计费准确性后予以追回或调整。"
            else:
                reason = f"该笔费用扣款存在金额争议。项目{record.item_code}对应的HIS结算金额与医保扣款金额相差{record.amount_diff}元，建议补充相关计费依据后申诉。"
        elif diff_type == DifferenceType.PROJECT_DIFF:
            reason = f"项目编码{record.item_code}在医保目录中的适应证与实际诊断可能存在偏差，申请复核该项目是否符合医保报销条件。"
        elif diff_type == DifferenceType.ONLY_IN_DEDUCTION:
            reason = f"该患者（ID：{record.patient_id}）在结算日期{record.settlement_date}有一笔项目编码为{record.item_code}的扣款记录，但HIS系统中无对应结算明细，请求核实是否属于医院漏计或误扣。"
        elif diff_type == DifferenceType.ONLY_IN_HIS:
            reason = f"该患者（ID：{record.patient_id}）在结算日期{record.settlement_date}的HIS结算记录中包含项目编码{record.item_code}，但医保扣款单中无此记录，可能存在医保端漏录情况，申请补充录入。"
        else:
            reason = f"该笔结算记录（患者ID：{record.patient_id}，日期：{record.settlement_date}）经审核未发现明显异常，建议维持原结算结果。"

        return AppealReasonDraft(
            success=True,
            reason=reason,
            source="mock"
        )

    def _get_rule_based_reason(self, record: DifferenceRecord, score: AppealScore) -> AppealReasonDraft:
        """获取基于规则的理由摘要（LLM 不可用时的降级策略）"""
        reason_parts = []

        # 基于评分总结
        if score.summary:
            reason_parts.append(f"评分汇总：{score.summary}")

        # 基于建议
        if score.recommendation:
            reason_parts.append(f"建议：{score.recommendation}")

        # 基于扣分原因
        if score.deductions:
            reason_parts.append(f"主要问题：{'；'.join(score.deductions[:3])}")

        # 基于差异类型补充
        if record.difference_type == DifferenceType.AMOUNT_DIFF:
            reason_parts.append(f"金额差异为{record.amount_diff}元，建议核实计费标准后申诉。")
        elif record.difference_type == DifferenceType.ONLY_IN_DEDUCTION:
            reason_parts.append("此项目仅在扣款单中存在，HIS无对应记录，可能为医院漏计。")

        reason = "。".join(reason_parts) if reason_parts else "经规则引擎审核，该笔扣款建议申诉。"

        return AppealReasonDraft(
            success=True,
            reason=reason,
            source="rule_based"
        )

    def generate_appeal_reason(
        self,
        record: DifferenceRecord,
        score: AppealScore,
        use_llm: bool = True
    ) -> AppealReasonDraft:
        """
        生成申诉理由

        Args:
            record: 差异记录
            score: 申诉评分
            use_llm: 是否优先使用 LLM（若为 True 但 LLM 不可用，则降级到 rule_based）

        Returns:
            AppealReasonDraft: 申诉理由草稿
        """
        if use_llm and self.is_available:
            # 尝试使用 LLM
            prompt = self._build_prompt(record, score)
            result = self._call_llm(prompt)
            if result.success:
                return result
            # LLM 调用失败，降级到 rule_based
            return self._get_rule_based_reason(record, score)
        elif use_llm and not self.is_available:
            # LLM 不可用，使用 mock
            return self._get_mock_reason(record, score)
        else:
            # 不使用 LLM，直接使用 rule_based
            return self._get_rule_based_reason(record, score)

    def generate_batch_reasons(
        self,
        records: List[DifferenceRecord],
        scores: List[AppealScore],
        use_llm: bool = True,
        progress_callback: Optional[callable] = None
    ) -> List[AppealReasonDraft]:
        """
        批量生成申诉理由

        Args:
            records: 差异记录列表
            scores: 申诉评分列表（与 records 一一对应）
            use_llm: 是否优先使用 LLM
            progress_callback: 进度回调函数，接受 (current, total) 参数

        Returns:
            List[AppealReasonDraft]: 申诉理由草稿列表
        """
        results = []
        total = len(records)

        for i, (record, score) in enumerate(zip(records, scores)):
            result = self.generate_appeal_reason(record, score, use_llm)
            results.append(result)

            if progress_callback:
                progress_callback(i + 1, total)

        return results


def create_llm_helper(
    api_key: Optional[str] = None,
    model: str = "claude-sonnet-4-20250514"
) -> LLMHelper:
    """
    工厂函数：创建 LLM 辅助器实例

    Args:
        api_key: Anthropic API key
        model: 模型名称

    Returns:
        LLMHelper: LLM 辅助器实例
    """
    return LLMHelper(api_key=api_key, model=model)