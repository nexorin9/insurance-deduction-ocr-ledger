"""
数据模型模块
定义扣款单数据模型、DeductionItem、HISRecord、DifferenceRecord 等核心数据结构
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional, List
from enum import Enum


class DifferenceType(Enum):
    """差异类型枚举"""
    AMOUNT_DIFF = "金额差异"           # 金额不一致
    PROJECT_DIFF = "项目差异"         # 项目编码不一致
    ONLY_IN_DEDUCTION = "仅扣款单有"   # 仅在扣款单中存在
    ONLY_IN_HIS = "仅HIS有"           # 仅在HIS中存在
    NO_DIFF = "无差异"                # 无差异


class AppealLevel(Enum):
    """申诉级别枚举"""
    HIGH = "高可行性"      # 评分 >= 70
    MEDIUM = "中可行性"    # 评分 40-69
    LOW = "低可行性"       # 评分 < 40


@dataclass
class DeductionItem:
    """
    医保扣款单记录
    对应 OCR 识别出来的扣款明细
    """
    # 患者信息
    patient_id: str                           # 患者ID
    patient_name: str                         # 患者姓名

    # 结算信息
    settlement_date: date                     # 结算日期
    settlement_amount: float                  # 扣款金额（元）

    # 项目信息
    item_code: str                            # 医保目录项目编码
    item_name: str                            # 项目名称

    # 扣款原因
    deduction_reason_code: str                # 扣款原因代码
    deduction_reason_desc: str                # 扣款原因描述

    # OCR 识别信息
    ocr_confidence: float = 0.0              # OCR 识别置信度
    raw_text: str = ""                        # OCR 原始文本
    source_image: str = ""                    # 来源图片路径（批量处理时）

    # 附加信息
    hospital_code: str = ""                   # 医院编码
    department: str = ""                      # 科室
    page_number: int = 1                      # 页码（多页扣款单）


@dataclass
class HISRecord:
    """
    HIS 结算记录
    对应 HIS 系统导出的结算数据
    """
    # 患者信息
    patient_id: str                           # 患者ID
    patient_name: str                         # 患者姓名

    # 结算信息
    settlement_date: date                     # 结算日期
    settlement_amount: float                  # 结算金额（元）

    # 项目信息
    item_code: str                            # 项目编码
    item_name: str                            # 项目名称
    item_category: str = ""                   # 项目类别

    # 附加信息
    hospital_code: str = ""                   # 医院编码
    department: str = ""                      # 科室
    visit_id: str = ""                        # 就诊ID
    record_id: str = ""                       # 记录ID


@dataclass
class DifferenceRecord:
    """
    差异记录
    扣款单与 HIS 记录对齐后发现的差异
    """
    # 关键对齐字段
    patient_id: str                           # 患者ID
    settlement_date: date                     # 结算日期
    item_code: str                            # 项目编码

    # 差异信息
    difference_type: DifferenceType           # 差异类型
    deduction_amount: float                   # 扣款单金额
    his_amount: float                        # HIS金额
    amount_diff: float                       # 金额差异

    # 来源记录
    deduction_item: Optional[DeductionItem] = None   # 对应的扣款单记录
    his_record: Optional[HISRecord] = None           # 对应的HIS记录

    # 申诉信息
    appeal_score: int = 0                    # 申诉可行性评分（0-100）
    appeal_reason: str = ""                   # 申诉理由

    # 元数据
    match_confidence: float = 0.0             # 匹配置信度
    notes: str = ""                            # 备注


@dataclass
class AppealScore:
    """
    申诉评分详情
    记录申诉评分的各项构成
    """
    total_score: int                          # 总分（0-100）
    appeal_level: AppealLevel                 # 申诉级别

    # 各项评分因素
    catalog_match: int = 0                    # 医保目录匹配得分
    indication_match: int = 0                 # 适应证匹配得分
    amount_valid: int = 0                     # 金额合规得分
    documentation: int = 0                    # 文档完整得分

    # 扣分项
    deductions: List[str] = field(default_factory=list)  # 扣分原因列表

    # 详细说明
    summary: str = ""                         # 评分总结
    recommendation: str = ""                 # 建议