"""字段提取器模块：从 OCR 识别结果中提取关键字段"""
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from src.logger import get_logger
from src.models import DeductionItem, DifferenceType

logger = get_logger(__name__)


@dataclass
class ExtractionConfidence:
    """字段提取置信度"""
    field_name: str
    confidence: float  # 0-1
    raw_value: str = ""


@dataclass
class ExtractionResult:
    """字段提取结果"""
    patient_id: Optional[str] = None
    patient_name: Optional[str] = None
    settlement_date: Optional[date] = None
    settlement_amount: Optional[float] = None
    item_code: Optional[str] = None
    item_name: Optional[str] = None
    deduction_reason_code: Optional[str] = None
    deduction_reason_desc: Optional[str] = None
    hospital_code: Optional[str] = None
    department: Optional[str] = None

    # 置信度评估
    confidences: List[ExtractionConfidence] = field(default_factory=list)

    # OCR 原始文本
    raw_text: str = ""

    # 提取状态
    success: bool = True
    error_message: str = ""

    def get_overall_confidence(self) -> float:
        """计算总体置信度（仅基于成功提取的字段）"""
        extracted = [c for c in self.confidences if c.confidence > 0]
        if not extracted:
            return 0.0
        return sum(c.confidence for c in extracted) / len(extracted)


class FieldExtractor:
    """字段提取器"""

    # 患者ID正则模式
    PATIENT_ID_PATTERNS = [
        r'患者\s*ID[：:]\s*(\d{10,18})',
        r'ID[：:]\s*(\d{10,18})',
        r'医保卡号[：:]\s*(\d{10,18})',
        r'卡号[：:]\s*(\d{10,18})',
        r'(\d{10,18})',
    ]

    # 患者姓名正则模式
    PATIENT_NAME_PATTERNS = [
        r'患者\s*姓名[：:]\s*([\u4e00-\u9fa5]{2,4})',
        r'姓名[：:]\s*([\u4e00-\u9fa5]{2,4})',
        r'([\u4e00-\u9fa5]{2,4})\s*患者',
    ]

    # 结算日期正则模式
    DATE_PATTERNS = [
        r'(\d{4})[年/\-](\d{1,2})[月/\-](\d{1,2})',
        r'(\d{4})(\d{2})(\d{2})',
    ]

    # 金额正则模式
    AMOUNT_PATTERNS = [
        r'扣款\s*金额[：:]\s*[¥￥]?\s*([\d,]+\.?\d*)',
        r'金额[：:]\s*[¥￥]?\s*([\d,]+\.?\d*)',
        r'[¥￥]\s*([\d,]+\.?\d*)',
    ]

    # 项目编码正则模式（ICD-9/ICD-10、医保目录编码）
    ITEM_CODE_PATTERNS = [
        r'项目\s*编码[：:]\s*([A-Z0-9]{6,15})',
        r'编码[：:]\s*([A-Z0-9]{6,15})',
        r'(31\d{6})',  # 医疗服务项目编码 31 开头
        r'(310\d{6})',
    ]

    # 扣款原因正则模式
    REASON_PATTERNS = [
        r'扣款\s*原因[：:]\s*(.+)',
        r'原因[：:]\s*(.+)',
        r'违规\s*类型[：:]\s*(.+)',
    ]

    # 科室正则模式
    DEPARTMENT_PATTERNS = [
        r'科室[：:]\s*([\u4e00-\u9fa5]{2,10})',
    ]

    # 医院编码正则模式
    HOSPITAL_CODE_PATTERNS = [
        r'医院\s*编码[：:]\s*([A-Z0-9]{4,10})',
        r'编码[：:]\s*([A-Z0-9]{4,10})',
        r'H(\d{4})',
    ]

    def __init__(self):
        self.extracted_fields: List[str] = []

    def extract(self, text: str, raw_text: str = "") -> ExtractionResult:
        """
        从 OCR 文本中提取所有字段

        Args:
            text: OCR 识别并后处理后的文本
            raw_text: OCR 原始文本（如有）

        Returns:
            ExtractionResult: 提取结果
        """
        result = ExtractionResult(raw_text=raw_text or text)

        try:
            # 提取各字段
            result.patient_id = self._extract_patient_id(text, result)
            result.patient_name = self._extract_patient_name(text, result)
            result.settlement_date = self._extract_settlement_date(text, result)
            result.settlement_amount = self._extract_settlement_amount(text, result)
            result.item_code = self._extract_item_code(text, result)
            result.item_name = self._extract_item_name(text, result)
            result.deduction_reason_code, result.deduction_reason_desc = \
                self._extract_deduction_reason(text, result)
            result.hospital_code = self._extract_hospital_code(text, result)
            result.department = self._extract_department(text, result)

            # 检查是否有必填字段缺失
            required_fields = [result.patient_id, result.settlement_date, result.settlement_amount]
            if any(f is None for f in required_fields):
                result.success = False
                result.error_message = "缺少必填字段"

            # 总体置信度低于阈值认为提取失败
            if result.get_overall_confidence() < 0.5:
                result.success = False
                result.error_message = "置信度过低"

        except Exception as e:
            logger.error(f"字段提取失败: {e}")
            result.success = False
            result.error_message = str(e)

        return result

    def _extract_patient_id(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取患者ID"""
        for pattern in self.PATIENT_ID_PATTERNS:
            match = re.search(pattern, text)
            if match:
                patient_id = match.group(1)
                confidence = self._evaluate_confidence(pattern, text)
                result.confidences.append(ExtractionConfidence(
                    field_name="patient_id",
                    confidence=confidence,
                    raw_value=patient_id
                ))
                return patient_id
        result.confidences.append(ExtractionConfidence(
            field_name="patient_id", confidence=0.0))
        return None

    def _extract_patient_name(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取患者姓名"""
        for pattern in self.PATIENT_NAME_PATTERNS:
            match = re.search(pattern, text)
            if match:
                name = match.group(1)
                confidence = self._evaluate_confidence(pattern, text)
                result.confidences.append(ExtractionConfidence(
                    field_name="patient_name",
                    confidence=confidence,
                    raw_value=name
                ))
                return name
        result.confidences.append(ExtractionConfidence(
            field_name="patient_name", confidence=0.0))
        return None

    def _extract_settlement_date(self, text: str, result: ExtractionResult) -> Optional[date]:
        """提取结算日期"""
        for pattern in self.DATE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                try:
                    if len(match.groups()) == 3:
                        year, month, day = match.groups()
                        year, month, day = int(year), int(month), int(day)
                    else:
                        # 处理连续数字格式 20240115
                        date_str = match.group(1)
                        year = int(date_str[:4])
                        month = int(date_str[4:6])
                        day = int(date_str[6:8])

                    # 验证日期有效性
                    if 1900 <= year <= 2030 and 1 <= month <= 12 and 1 <= day <= 31:
                        confidence = self._evaluate_confidence(pattern, text)
                        result.confidences.append(ExtractionConfidence(
                            field_name="settlement_date",
                            confidence=confidence
                        ))
                        return date(year, month, day)
                except (ValueError, InvalidOperation):
                    continue

        result.confidences.append(ExtractionConfidence(
            field_name="settlement_date", confidence=0.0))
        return None

    def _extract_settlement_amount(self, text: str, result: ExtractionResult) -> Optional[float]:
        """提取扣款金额"""
        for pattern in self.AMOUNT_PATTERNS:
            match = re.search(pattern, text)
            if match:
                try:
                    amount_str = match.group(1).replace(',', '')
                    amount = float(amount_str)
                    confidence = self._evaluate_confidence(pattern, text)
                    result.confidences.append(ExtractionConfidence(
                        field_name="settlement_amount",
                        confidence=confidence,
                        raw_value=str(amount)
                    ))
                    return amount
                except (ValueError, InvalidOperation):
                    continue

        result.confidences.append(ExtractionConfidence(
            field_name="settlement_amount", confidence=0.0))
        return None

    def _extract_item_code(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取项目编码（支持 ICD-9/ICD-10、医保目录编码）"""
        for pattern in self.ITEM_CODE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                code = match.group(1)
                confidence = self._evaluate_confidence(pattern, text)
                result.confidences.append(ExtractionConfidence(
                    field_name="item_code",
                    confidence=confidence,
                    raw_value=code
                ))
                return code

        result.confidences.append(ExtractionConfidence(
            field_name="item_code", confidence=0.0))
        return None

    def _extract_item_name(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取项目名称"""
        # 项目名称通常跟在项目编码后面
        item_code = result.confidences[-1].raw_value if result.confidences else None
        if item_code:
            # 查找项目编码后的文本作为项目名称
            pattern = rf'{re.escape(item_code)}[^\n]*?\n\s*([\u4e00-\u9fa5（），、:：\s]+)'
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                if name:
                    result.confidences.append(ExtractionConfidence(
                        field_name="item_name",
                        confidence=0.7,
                        raw_value=name
                    ))
                    return name

        # 从文本中直接查找项目名称关键词
        item_name_patterns = [
            r'项目\s*名称[：:]\s*([\u4e00-\u9fa5（），、:：\s]+)',
            r'名称[：:]\s*([\u4e00-\u9fa5（），、:：\s]+)',
        ]
        for pattern in item_name_patterns:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                result.confidences.append(ExtractionConfidence(
                    field_name="item_name",
                    confidence=self._evaluate_confidence(pattern, text),
                    raw_value=name
                ))
                return name

        result.confidences.append(ExtractionConfidence(
            field_name="item_name", confidence=0.0))
        return None

    def _extract_deduction_reason(self, text: str, result: ExtractionResult) -> Tuple[Optional[str], Optional[str]]:
        """提取扣款原因（代码和描述）"""
        for pattern in self.REASON_PATTERNS:
            match = re.search(pattern, text)
            if match:
                reason_text = match.group(1).strip()
                confidence = self._evaluate_confidence(pattern, text)

                # 尝试解析原因代码
                code, desc = self._parse_reason_code(reason_text)
                result.confidences.append(ExtractionConfidence(
                    field_name="deduction_reason",
                    confidence=confidence,
                    raw_value=reason_text
                ))
                return code, desc

        result.confidences.append(ExtractionConfidence(
            field_name="deduction_reason", confidence=0.0))
        return None, None

    def _parse_reason_code(self, reason_text: str) -> Tuple[Optional[str], str]:
        """解析扣款原因文本，提取代码和描述"""
        # 常见扣款原因代码映射
        reason_code_map = {
            '项目适应证不符': 'R001',
            '适应证不符': 'R001',
            '项目不符合医保目录': 'R002',
            '目录外项目': 'R002',
            '超限使用': 'R003',
            '超量使用': 'R004',
            '重复收费': 'R005',
            '分解收费': 'R006',
            '串换项目': 'R007',
            '材料加收违规': 'R008',
            '费用与项目不符': 'R009',
            '其他': 'R999',
        }

        # 查找原因代码
        code = None
        desc = reason_text
        for reason_desc, reason_code in reason_code_map.items():
            if reason_desc in reason_text:
                code = reason_code
                desc = reason_desc
                break

        if code is None:
            # 尝试从文本中提取数字代码
            code_match = re.search(r'[R北](\d{3})', reason_text)
            if code_match:
                code = 'R' + code_match.group(1)

        return code, desc

    def _extract_hospital_code(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取医院编码"""
        for pattern in self.HOSPITAL_CODE_PATTERNS:
            match = re.search(pattern, text)
            if match:
                code = match.group(1)
                confidence = self._evaluate_confidence(pattern, text)
                result.confidences.append(ExtractionConfidence(
                    field_name="hospital_code",
                    confidence=confidence,
                    raw_value=code
                ))
                return code
        result.confidences.append(ExtractionConfidence(
            field_name="hospital_code", confidence=0.0))
        return None

    def _extract_department(self, text: str, result: ExtractionResult) -> Optional[str]:
        """提取科室"""
        for pattern in self.DEPARTMENT_PATTERNS:
            match = re.search(pattern, text)
            if match:
                dept = match.group(1)
                confidence = self._evaluate_confidence(pattern, text)
                result.confidences.append(ExtractionConfidence(
                    field_name="department",
                    confidence=confidence,
                    raw_value=dept
                ))
                return dept
        result.confidences.append(ExtractionConfidence(
            field_name="department", confidence=0.0))
        return None

    def _evaluate_confidence(self, pattern: str, text: str) -> float:
        """评估某个模式的匹配置信度"""
        match = re.search(pattern, text)
        if not match:
            return 0.0

        # 基于匹配位置评估置信度
        # 越靠前的匹配通常越可靠
        match_pos = match.start()
        text_length = len(text)
        position_score = 1.0 - (match_pos / text_length) if text_length > 0 else 0.5

        return min(0.95, max(0.5, position_score + 0.3))

    def to_deduction_item(self, extraction: ExtractionResult,
                          ocr_confidence: float = 0.0) -> DeductionItem:
        """将提取结果转换为 DeductionItem"""
        return DeductionItem(
            patient_id=extraction.patient_id or "",
            patient_name=extraction.patient_name or "",
            settlement_date=extraction.settlement_date,
            settlement_amount=extraction.settlement_amount or 0.0,
            item_code=extraction.item_code or "",
            item_name=extraction.item_name or "",
            deduction_reason_code=extraction.deduction_reason_code or "",
            deduction_reason_desc=extraction.deduction_reason_desc or "",
            ocr_confidence=ocr_confidence,
            raw_text=extraction.raw_text,
            hospital_code=extraction.hospital_code or "",
            department=extraction.department or ""
        )


def extract_fields_from_text(text: str) -> ExtractionResult:
    """便捷函数：从文本提取字段"""
    extractor = FieldExtractor()
    return extractor.extract(text)