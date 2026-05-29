"""
API 路由定义
"""
import sys
import os
from pathlib import Path
from typing import Optional

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from src.models import DeductionItem, HISRecord, DifferenceRecord
from src.preprocessor import ImagePreprocessor
from src.ocr_engine import OCREngine
from src.field_extractor import FieldExtractor
from src.his_reader import HISReader
from src.alignment_engine import AlignmentEngine, AlignmentConfig
from src.rule_engine import RuleEngine
from src.llm_helper import create_llm_helper
from src.ledger_exporter import LedgerExporter
from src.html_report_generator import HtmlReportGenerator

router = APIRouter()


class AppealScoreResponse(BaseModel):
    """申诉评分响应模型"""
    record_id: str
    score: int
    reasons: list
    recommendation: str


class LedgerRecord(BaseModel):
    """台账记录模型"""
    patient_id: str
    patient_name: str
    deduction_item: str
    deduction_amount: float
    his_amount: float
    difference_amount: float
    appeal_score: int
    appeal_reason: str
    difference_type: str


@router.post("/upload-deduction")
async def upload_deduction(file: UploadFile = File(...)):
    """上传扣款单图片，进行 OCR 识别和字段提取"""
    try:
        # 保存上传的文件
        upload_dir = Path(__file__).parent.parent / "data" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        file_path = upload_dir / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # OCR 处理
        preprocessor = ImagePreprocessor()
        processed_image = preprocessor.process(str(file_path))

        ocr_engine = OCREngine()
        ocr_result = ocr_engine.recognize(processed_image)

        # 字段提取
        field_extractor = FieldExtractor()
        deduction_items = field_extractor.extract(ocr_result)

        return JSONResponse({
            "success": True,
            "filename": file.filename,
            "record_count": len(deduction_items),
            "records": [
                {
                    "patient_id": item.patient_id,
                    "patient_name": item.patient_name,
                    "item_code": item.item_code,
                    "item_name": item.item_name,
                    "amount": item.amount,
                    "deduction_reason": item.deduction_reason,
                    "settlement_date": item.settlement_date
                }
                for item in deduction_items
            ]
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload-his")
async def upload_his(file: UploadFile = File(...)):
    """上传 HIS 数据文件"""
    try:
        # 保存上传的文件
        upload_dir = Path(__file__).parent.parent / "data" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        file_path = upload_dir / file.filename
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 读取 HIS 数据
        his_reader = HISReader()
        his_records = his_reader.read(str(file_path))

        return JSONResponse({
            "success": True,
            "filename": file.filename,
            "record_count": len(his_records),
            "records": [
                {
                    "patient_id": record.patient_id,
                    "patient_name": record.patient_name,
                    "item_code": record.item_code,
                    "item_name": record.item_name,
                    "amount": record.amount,
                    "settlement_date": record.settlement_date
                }
                for record in his_records
            ]
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/align")
async def align_data(
    deduction_file: UploadFile = File(...),
    his_file: UploadFile = File(...),
    catalog_file: Optional[UploadFile] = File(None)
):
    """执行扣款单与 HIS 数据对齐"""
    try:
        upload_dir = Path(__file__).parent.parent / "data" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        # 保存上传的文件
        deduction_path = upload_dir / deduction_file.filename
        his_path = upload_dir / his_file.filename

        with open(deduction_path, "wb") as f:
            f.write(await deduction_file.read())

        with open(his_path, "wb") as f:
            f.write(await his_file.read())

        # OCR 处理扣款单
        preprocessor = ImagePreprocessor()
        processed_image = preprocessor.process(str(deduction_path))

        ocr_engine = OCREngine()
        ocr_result = ocr_engine.recognize(processed_image)

        field_extractor = FieldExtractor()
        deduction_items = field_extractor.extract(ocr_result)

        # 读取 HIS 数据
        his_reader = HISReader()
        his_records = his_reader.read(str(his_path))

        # 执行对齐
        alignment_engine = AlignmentEngine(AlignmentConfig())
        difference_records = alignment_engine.align(deduction_items, his_records)

        return JSONResponse({
            "success": True,
            "difference_count": len(difference_records),
            "records": [
                {
                    "patient_id": record.patient_id,
                    "patient_name": record.patient_name,
                    "item_name": record.item_name,
                    "deduction_amount": record.deduction_amount,
                    "his_amount": record.his_amount,
                    "difference_amount": record.difference_amount,
                    "difference_type": record.difference_type.value
                }
                for record in difference_records
            ]
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-ledger")
async def generate_ledger(
    deduction_file: UploadFile = File(...),
    his_file: UploadFile = File(...),
    catalog_file: Optional[UploadFile] = File(None),
    use_llm: bool = Form(False)
):
    """生成完整台账报告"""
    try:
        upload_dir = Path(__file__).parent.parent / "data" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        # 保存上传的文件
        deduction_path = upload_dir / deduction_file.filename
        his_path = upload_dir / his_file.filename

        with open(deduction_path, "wb") as f:
            f.write(await deduction_file.read())

        with open(his_path, "wb") as f:
            f.write(await his_file.read())

        # 处理流程
        preprocessor = ImagePreprocessor()
        processed_image = preprocessor.process(str(deduction_path))

        ocr_engine = OCREngine()
        ocr_result = ocr_engine.recognize(processed_image)

        field_extractor = FieldExtractor()
        deduction_items = field_extractor.extract(ocr_result)

        his_reader = HISReader()
        his_records = his_reader.read(str(his_path))

        alignment_engine = AlignmentEngine(AlignmentConfig())
        difference_records = alignment_engine.align(deduction_items, his_records)

        # 申诉评分
        rule_engine = RuleEngine()
        llm_helper = create_llm_helper() if use_llm else None

        scored_records = []
        for record in difference_records:
            score = rule_engine.apply_rules(record)
            record.appeal_score = score.total_score

            if record.appeal_score >= 50:
                if llm_helper:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=True)
                else:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=False)
                record.appeal_reason = reason_draft.reason
            else:
                record.appeal_reason = score.recommendation

            scored_records.append(record)

        # 排序
        scored_records.sort(key=lambda r: r.appeal_score, reverse=True)

        # 生成报告
        exporter = LedgerExporter()
        csv_path = upload_dir / "deduction_ledger.csv"
        exporter.export_to_csv(scored_records, str(csv_path))

        html_gen = HtmlReportGenerator()
        html_path = upload_dir / "deduction_ledger_report.html"
        html_gen.generate_report(scored_records, str(html_path))

        return JSONResponse({
            "success": True,
            "csv_path": str(csv_path),
            "html_path": str(html_path),
            "summary": {
                "total_records": len(deduction_items),
                "his_records": len(his_records),
                "difference_records": len(difference_records),
                "high_appeal": sum(1 for r in scored_records if r.appeal_score >= 70),
                "medium_appeal": sum(1 for r in scored_records if 40 <= r.appeal_score < 70),
                "low_appeal": sum(1 for r in scored_records if r.appeal_score < 40)
            }
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/report/{report_type}")
async def get_report(report_type: str):
    """获取台账报告"""
    try:
        upload_dir = Path(__file__).parent.parent / "data" / "uploads"

        if report_type == "csv":
            csv_path = upload_dir / "deduction_ledger.csv"
            if not csv_path.exists():
                raise HTTPException(status_code=404, detail="CSV 报告不存在")
            return JSONResponse({
                "success": True,
                "path": str(csv_path)
            })
        elif report_type == "html":
            html_path = upload_dir / "deduction_ledger_report.html"
            if not html_path.exists():
                raise HTTPException(status_code=404, detail="HTML 报告不存在")
            return JSONResponse({
                "success": True,
                "path": str(html_path)
            })
        else:
            raise HTTPException(status_code=400, detail="未知的报告类型")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))