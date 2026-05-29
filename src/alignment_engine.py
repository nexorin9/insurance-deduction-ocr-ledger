"""
扣款单-HIS 对齐引擎
使用患者ID+结算日期+项目编码作为对齐键，将 OCR 扣款明细与 HIS 结算数据对齐，生成差异记录
"""
from src.logger import get_logger
from typing import List, Dict, Tuple, Optional
from datetime import date, timedelta
from dataclasses import dataclass

from src.models import DeductionItem, HISRecord, DifferenceRecord, DifferenceType

logger = get_logger(__name__)


@dataclass
class AlignmentConfig:
    """对齐配置"""
    date_tolerance_days: int = 1  # 日期容差（天）
    fuzzy_name_threshold: float = 0.8  # 名称相似度阈值


class AlignmentEngine:
    """扣款单-HIS 对齐引擎"""

    def __init__(self, config: Optional[AlignmentConfig] = None):
        self.config = config or AlignmentConfig()
        self._exact_matched: set = set()  # 记录已精确匹配的记录

    def align(self, deductions: List[DeductionItem], his_records: List[HISRecord]) -> List[DifferenceRecord]:
        """
        执行扣款单与 HIS 记录的对齐

        Args:
            deductions: 扣款单记录列表
            his_records: HIS 记录列表

        Returns:
            差异记录列表
        """
        # 构建 HIS 记录的索引
        his_index = self._build_his_index(his_records)

        results: List[DifferenceRecord] = []

        # 第一遍：精确匹配（患者ID + 日期 + 项目编码）
        for deduction in deductions:
            match_key = (deduction.patient_id, deduction.settlement_date, deduction.item_code)
            if match_key in his_index:
                his_record = his_index[match_key]
                # 计算差异
                amount_diff = deduction.settlement_amount - his_record.settlement_amount
                if abs(amount_diff) < 0.01:
                    diff_type = DifferenceType.NO_DIFF
                else:
                    diff_type = DifferenceType.AMOUNT_DIFF

                results.append(DifferenceRecord(
                    patient_id=deduction.patient_id,
                    settlement_date=deduction.settlement_date,
                    item_code=deduction.item_code,
                    difference_type=diff_type,
                    deduction_amount=deduction.settlement_amount,
                    his_amount=his_record.settlement_amount,
                    amount_diff=amount_diff,
                    deduction_item=deduction,
                    his_record=his_record,
                    match_confidence=1.0
                ))
            else:
                # 精确匹配失败，尝试模糊匹配
                fuzzy_result = self._fuzzy_match(deduction, his_records, his_index)
                if fuzzy_result:
                    results.append(fuzzy_result)
                else:
                    # 仅在扣款单中有记录
                    results.append(DifferenceRecord(
                        patient_id=deduction.patient_id,
                        settlement_date=deduction.settlement_date,
                        item_code=deduction.item_code,
                        difference_type=DifferenceType.ONLY_IN_DEDUCTION,
                        deduction_amount=deduction.settlement_amount,
                        his_amount=0.0,
                        amount_diff=deduction.settlement_amount,
                        deduction_item=deduction,
                        his_record=None,
                        match_confidence=0.5
                    ))

        # 第二遍：检查 HIS 中有但扣款单中没有的记录
        matched_deduction_keys = set()
        for r in results:
            if r.deduction_item:
                key = (r.deduction_item.patient_id, r.deduction_item.settlement_date, r.deduction_item.item_code)
                matched_deduction_keys.add(key)

        for his_record in his_records:
            key = (his_record.patient_id, his_record.settlement_date, his_record.item_code)
            if key not in matched_deduction_keys:
                # 检查是否已经通过模糊匹配找到
                already_found = any(
                    r.his_record == his_record and r.difference_type != DifferenceType.ONLY_IN_HIS
                    for r in results
                )
                if not already_found:
                    results.append(DifferenceRecord(
                        patient_id=his_record.patient_id,
                        settlement_date=his_record.settlement_date,
                        item_code=his_record.item_code,
                        difference_type=DifferenceType.ONLY_IN_HIS,
                        deduction_amount=0.0,
                        his_amount=his_record.settlement_amount,
                        amount_diff=-his_record.settlement_amount,
                        deduction_item=None,
                        his_record=his_record,
                        match_confidence=0.5
                    ))

        logger.info(f"对齐完成：共 {len(results)} 条差异记录")
        return results

    def _build_his_index(self, his_records: List[HISRecord]) -> Dict[Tuple, HISRecord]:
        """构建 HIS 记录的索引"""
        index: Dict[Tuple, HISRecord] = {}
        for record in his_records:
            key = (record.patient_id, record.settlement_date, record.item_code)
            # 如果有多个相同键，取第一个（实际场景中应该更复杂）
            if key not in index:
                index[key] = record
        return index

    def _fuzzy_match(self, deduction: DeductionItem, his_records: List[HISRecord],
                     exact_index: Dict[Tuple, HISRecord]) -> Optional[DifferenceRecord]:
        """
        模糊匹配：当精确匹配失败时，使用日期范围+名称相似度兜底

        Args:
            deduction: 扣款单记录
            his_records: HIS 记录列表
            exact_index: 精确匹配的索引

        Returns:
            差异记录或 None
        """
        # 日期容差匹配
        date_tolerance = timedelta(days=self.config.date_tolerance_days)
        candidate_records: List[HISRecord] = []

        for record in his_records:
            # 检查患者ID是否相同
            if record.patient_id != deduction.patient_id:
                continue

            # 检查日期是否在容差范围内
            date_diff = abs((record.settlement_date - deduction.settlement_date).days)
            if date_diff > self.config.date_tolerance_days:
                continue

            # 检查项目编码是否相同
            if record.item_code == deduction.item_code:
                candidate_records.append(record)
                continue

            # 项目编码不同但名称相似
            name_similarity = self._calculate_name_similarity(
                deduction.item_name, record.item_name
            )
            if name_similarity >= self.config.fuzzy_name_threshold:
                candidate_records.append(record)

        if not candidate_records:
            return None

        # 选择最佳匹配
        best_record = min(candidate_records, key=lambda r: (
            abs((r.settlement_date - deduction.settlement_date).days),
            -self._calculate_name_similarity(deduction.item_name, r.item_name)
        ))

        # 计算差异
        amount_diff = deduction.settlement_amount - best_record.settlement_amount
        if abs(amount_diff) < 0.01:
            diff_type = DifferenceType.NO_DIFF
        else:
            diff_type = DifferenceType.AMOUNT_DIFF

        # 计算匹配置信度
        date_diff = abs((best_record.settlement_date - deduction.settlement_date).days)
        name_sim = self._calculate_name_similarity(deduction.item_name, best_record.item_name)
        item_code_match = 1.0 if best_record.item_code == deduction.item_code else 0.5
        match_confidence = (1.0 - date_diff / 10) * 0.3 + name_sim * 0.3 + item_code_match * 0.4
        match_confidence = min(0.95, max(0.3, match_confidence))

        return DifferenceRecord(
            patient_id=deduction.patient_id,
            settlement_date=deduction.settlement_date,
            item_code=deduction.item_code,
            difference_type=diff_type,
            deduction_amount=deduction.settlement_amount,
            his_amount=best_record.settlement_amount,
            amount_diff=amount_diff,
            deduction_item=deduction,
            his_record=best_record,
            match_confidence=match_confidence,
            notes=f"模糊匹配（日期容差{date_diff}天，名称相似度{name_sim:.2f}）"
        )

    def _calculate_name_similarity(self, name1: str, name2: str) -> float:
        """
        计算项目名称的相似度
        使用简单的字符重叠率
        """
        if not name1 or not name2:
            return 0.0

        # 移除空格和标点
        s1 = set(name1.replace(' ', '').replace('（', '').replace('）', ''))
        s2 = set(name2.replace(' ', '').replace('（', '').replace('）', ''))

        # Jaccard 相似度
        intersection = len(s1 & s2)
        union = len(s1 | s2)

        if union == 0:
            return 0.0

        return intersection / union


def align_deductions(deductions: List[DeductionItem], his_records: List[HISRecord],
                     config: Optional[AlignmentConfig] = None) -> List[DifferenceRecord]:
    """
    便捷函数：执行扣款单与 HIS 记录对齐

    Args:
        deductions: 扣款单记录列表
        his_records: HIS 记录列表
        config: 对齐配置

    Returns:
        差异记录列表
    """
    engine = AlignmentEngine(config)
    return engine.align(deductions, his_records)


def align_deductions_streaming(deductions: List[DeductionItem],
                               his_chunk_generator,
                               config: Optional[AlignmentConfig] = None):
    """
    流式对齐：分块处理 HIS 数据，适用于大文件

    Args:
        deductions: 扣款单记录列表
        his_chunk_generator: HIS 数据分块生成器（每块为 List[HISRecord]）
        config: 对齐配置

    Yields:
        DifferenceRecord: 差异记录（边处理边产出）
    """
    engine = AlignmentEngine(config)
    # 用于追踪已匹配的 HIS 记录
    processed_his_keys: set = set()
    # 用于追踪扣款单中已完全处理的记录
    matched_deduction_keys: set = set()

    for chunk_idx, his_chunk in enumerate(his_chunk_generator):
        logger.info(f"处理第 {chunk_idx + 1} 块 HIS 数据，共 {len(his_chunk)} 条记录")

        for deduction in deductions:
            match_key = (deduction.patient_id, deduction.settlement_date, deduction.item_code)

            if match_key in processed_his_keys:
                continue

            # 在当前块中查找匹配
            found = False
            for idx, his_record in enumerate(his_chunk):
                chunk_key = (his_record.patient_id, his_record.settlement_date, his_record.item_code)
                if chunk_key == match_key:
                    # 计算差异
                    amount_diff = deduction.settlement_amount - his_record.settlement_amount
                    if abs(amount_diff) < 0.01:
                        diff_type = DifferenceType.NO_DIFF
                    else:
                        diff_type = DifferenceType.AMOUNT_DIFF

                    matched_deduction_keys.add(match_key)
                    processed_his_keys.add(chunk_key)

                    yield DifferenceRecord(
                        patient_id=deduction.patient_id,
                        settlement_date=deduction.settlement_date,
                        item_code=deduction.item_code,
                        difference_type=diff_type,
                        deduction_amount=deduction.settlement_amount,
                        his_amount=his_record.settlement_amount,
                        amount_diff=amount_diff,
                        deduction_item=deduction,
                        his_record=his_record,
                        match_confidence=1.0
                    )
                    found = True
                    break

            if not found:
                # 精确匹配失败，尝试模糊匹配
                fuzzy_result = engine._fuzzy_match(deduction, his_chunk, {})
                if fuzzy_result:
                    matched_deduction_keys.add(match_key)
                    yield fuzzy_result

        # 处理仅在扣款单中有的记录（当所有块处理完后）

    # 产出仅在扣款单中有但未匹配的记录
    for deduction in deductions:
        match_key = (deduction.patient_id, deduction.settlement_date, deduction.item_code)
        if match_key not in matched_deduction_keys:
            yield DifferenceRecord(
                patient_id=deduction.patient_id,
                settlement_date=deduction.settlement_date,
                item_code=deduction.item_code,
                difference_type=DifferenceType.ONLY_IN_DEDUCTION,
                deduction_amount=deduction.settlement_amount,
                his_amount=0.0,
                amount_diff=deduction.settlement_amount,
                deduction_item=deduction,
                his_record=None,
                match_confidence=0.5
            )