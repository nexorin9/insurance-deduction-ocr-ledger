"""
HIS 数据读取模块
读取 HIS 结算数据（CSV/JSON/Excel 格式），支持多格式导入
"""
import csv
import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import date, datetime

from src.models import HISRecord
from src.logger import get_logger

logger = get_logger(__name__)


class HISDataReader:
    """HIS 数据读取器基类"""

    def read(self, file_path: str) -> List[HISRecord]:
        """读取 HIS 数据文件"""
        raise NotImplementedError

    def read_chunked(self, file_path: str, chunk_size: int = 10000):
        """
        分块读取 HIS 数据文件（生成器模式，适用于大文件）

        Args:
            file_path: 文件路径
            chunk_size: 每块记录数

        Yields:
            List[HISRecord]: 分块记录列表
        """
        raise NotImplementedError


class CSVHisReader(HISDataReader):
    """HIS CSV 读取器"""

    def read(self, file_path: str) -> List[HISRecord]:
        records = []
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = self._parse_row(row)
                    if record:
                        records.append(record)
                except Exception as e:
                    logger.warning(f"解析 CSV 行失败: {e}, 行内容: {row}")
                    continue

        logger.info(f"从 CSV 读取了 {len(records)} 条记录")
        return records

    def read_chunked(self, file_path: str, chunk_size: int = 10000):
        """
        分块读取 CSV 文件（生成器模式，适用于大文件）

        Args:
            file_path: 文件路径
            chunk_size: 每块记录数

        Yields:
            List[HISRecord]: 分块记录列表
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        chunk: List[HISRecord] = []
        total_read = 0

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = self._parse_row(row)
                    if record:
                        chunk.append(record)
                        total_read += 1
                except Exception as e:
                    logger.warning(f"解析 CSV 行失败: {e}, 行内容: {row}")
                    continue

                if len(chunk) >= chunk_size:
                    logger.info(f"已读取 {total_read} 条记录，当前块 {len(chunk)} 条")
                    yield chunk
                    chunk = []

            if chunk:
                logger.info(f"CSV 读取完成，共 {total_read} 条记录，最后一块 {len(chunk)} 条")
                yield chunk

    def _parse_row(self, row: Dict[str, str]) -> Optional[HISRecord]:
        """解析 CSV 行"""
        patient_id = row.get('患者ID') or row.get('patient_id') or row.get('patientId') or ""
        settlement_date_str = row.get('结算日期') or row.get('settlement_date') or row.get('结算时间') or ""

        if not patient_id or not settlement_date_str:
            return None

        settlement_date = self._parse_date(settlement_date_str)
        if not settlement_date:
            return None

        amount_str = row.get('结算金额') or row.get('settlement_amount') or row.get('金额') or "0"
        amount = self._parse_amount(amount_str)

        item_code = row.get('项目编码') or row.get('item_code') or row.get('项目代码') or ""
        item_name = row.get('项目名称') or row.get('item_name') or row.get('项目') or ""

        return HISRecord(
            patient_id=patient_id.strip(),
            patient_name=row.get('患者姓名') or row.get('patient_name') or row.get('姓名') or "",
            settlement_date=settlement_date,
            settlement_amount=amount,
            item_code=item_code.strip(),
            item_name=item_name.strip(),
            item_category=row.get('项目类别') or row.get('category') or "",
            hospital_code=row.get('医院编码') or row.get('hospital_code') or "",
            department=row.get('科室') or row.get('department') or "",
            visit_id=row.get('就诊ID') or row.get('visit_id') or "",
            record_id=row.get('记录ID') or row.get('record_id') or ""
        )

    def _parse_date(self, date_str: str) -> Optional[date]:
        """解析日期字符串"""
        if not date_str:
            return None

        date_str = date_str.strip()

        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y%m%d",
            "%Y年%m月%d日",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.date()
            except ValueError:
                continue

        return None

    def _parse_amount(self, amount_str: str) -> float:
        """解析金额字符串"""
        if not amount_str:
            return 0.0

        cleaned = amount_str.replace('¥', '').replace('￥', '').replace(',', '').strip()
        try:
            return float(cleaned)
        except ValueError:
            return 0.0


class JSONHisReader(HISDataReader):
    """HIS JSON 读取器"""

    def read(self, file_path: str) -> List[HISRecord]:
        records = []
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            if 'data' in data:
                items = data['data']
            elif 'records' in data:
                items = data['records']
            elif 'his_records' in data:
                items = data['his_records']
            else:
                items = [data]
        else:
            raise ValueError(f"不支持的 JSON 格式: {type(data)}")

        for item in items:
            try:
                record = self._parse_item(item)
                if record:
                    records.append(record)
            except Exception as e:
                logger.warning(f"解析 JSON 项失败: {e}, 内容: {item}")
                continue

        logger.info(f"从 JSON 读取了 {len(records)} 条记录")
        return records

    def read_chunked(self, file_path: str, chunk_size: int = 10000):
        """
        分块读取 JSON 文件（生成器模式，适用于大文件）

        Args:
            file_path: 文件路径
            chunk_size: 每块记录数

        Yields:
            List[HISRecord]: 分块记录列表
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            if 'data' in data:
                items = data['data']
            elif 'records' in data:
                items = data['records']
            elif 'his_records' in data:
                items = data['his_records']
            else:
                items = [data]
        else:
            raise ValueError(f"不支持的 JSON 格式: {type(data)}")

        chunk: List[HISRecord] = []
        total_read = 0

        for item in items:
            try:
                record = self._parse_item(item)
                if record:
                    chunk.append(record)
                    total_read += 1
            except Exception as e:
                logger.warning(f"解析 JSON 项失败: {e}, 内容: {item}")
                continue

            if len(chunk) >= chunk_size:
                logger.info(f"已读取 {total_read} 条记录，当前块 {len(chunk)} 条")
                yield chunk
                chunk = []

        if chunk:
            logger.info(f"JSON 读取完成，共 {total_read} 条记录，最后一块 {len(chunk)} 条")
            yield chunk

    def _parse_item(self, item: Dict[str, Any]) -> Optional[HISRecord]:
        """解析 JSON 项"""
        patient_id = (
            item.get('patient_id') or
            item.get('patientId') or
            item.get('患者ID') or
            item.get('id')
        )

        date_fields = ['settlement_date', 'settlementDate', '结算日期', '结算时间', 'date']
        settlement_date = None
        for field in date_fields:
            if field in item:
                settlement_date = self._parse_date(str(item[field]))
                if settlement_date:
                    break

        if not patient_id or not settlement_date:
            return None

        amount_fields = ['settlement_amount', 'settlementAmount', '结算金额', '金额', 'amount']
        settlement_amount = 0.0
        for field in amount_fields:
            if field in item:
                settlement_amount = self._parse_amount(str(item[field]))
                break

        code_fields = ['item_code', 'itemCode', '项目编码', '项目代码', 'code']
        item_code = ""
        for field in code_fields:
            if field in item:
                item_code = str(item[field]).strip()
                break

        name_fields = ['item_name', 'itemName', '项目名称', '项目', 'name']
        item_name = ""
        for field in name_fields:
            if field in item:
                item_name = str(item[field]).strip()
                break

        return HISRecord(
            patient_id=str(patient_id).strip(),
            patient_name=str(item.get('patient_name') or item.get('patientName') or item.get('患者姓名') or item.get('姓名') or '').strip(),
            settlement_date=settlement_date,
            settlement_amount=settlement_amount,
            item_code=item_code,
            item_name=item_name,
            item_category=str(item.get('item_category') or item.get('itemCategory') or item.get('项目类别') or '').strip(),
            hospital_code=str(item.get('hospital_code') or item.get('hospitalCode') or item.get('医院编码') or '').strip(),
            department=str(item.get('department') or item.get('科室') or '').strip(),
            visit_id=str(item.get('visit_id') or item.get('visitId') or item.get('就诊ID') or '').strip(),
            record_id=str(item.get('record_id') or item.get('recordId') or item.get('记录ID') or '').strip()
        )

    def _parse_date(self, date_str: str) -> Optional[date]:
        """解析日期字符串"""
        if not date_str:
            return None

        date_str = date_str.strip()

        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y%m%d",
            "%Y年%m月%d日",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.date()
            except ValueError:
                continue

        return None

    def _parse_amount(self, amount_str: str) -> float:
        """解析金额字符串"""
        if not amount_str:
            return 0.0

        cleaned = str(amount_str).replace('¥', '').replace('￥', '').replace(',', '').strip()
        try:
            return float(cleaned)
        except ValueError:
            return 0.0


class ExcelHisReader(HISDataReader):
    """HIS Excel 读取器"""

    def read(self, file_path: str) -> List[HISRecord]:
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("读取 Excel 文件需要安装 pandas 和 openpyxl: pip install pandas openpyxl")

        records = []
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        df = pd.read_excel(path, engine='openpyxl')

        for _, row in df.iterrows():
            try:
                record = self._parse_row(row)
                if record:
                    records.append(record)
            except Exception as e:
                logger.warning(f"解析 Excel 行失败: {e}")
                continue

        logger.info(f"从 Excel 读取了 {len(records)} 条记录")
        return records

    def read_chunked(self, file_path: str, chunk_size: int = 10000):
        """
        分块读取 Excel 文件（生成器模式，适用于大文件）
        注意：Excel 文件需要整体加载后分块输出，无法像 CSV 那样流式读取

        Args:
            file_path: 文件路径
            chunk_size: 每块记录数

        Yields:
            List[HISRecord]: 分块记录列表
        """
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("读取 Excel 文件需要安装 pandas 和 openpyxl: pip install pandas openpyxl")

        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        logger.info("开始加载 Excel 文件（请耐心等待）...")
        df = pd.read_excel(path, engine='openpyxl')
        logger.info(f"Excel 文件加载完成，共 {len(df)} 行")

        chunk: List[HISRecord] = []
        total_read = 0

        for _, row in df.iterrows():
            try:
                record = self._parse_row(row)
                if record:
                    chunk.append(record)
                    total_read += 1
            except Exception as e:
                logger.warning(f"解析 Excel 行失败: {e}")
                continue

            if len(chunk) >= chunk_size:
                logger.info(f"已读取 {total_read} 条记录，当前块 {len(chunk)} 条")
                yield chunk
                chunk = []

        if chunk:
            logger.info(f"Excel 读取完成，共 {total_read} 条记录，最后一块 {len(chunk)} 条")
            yield chunk

    def _parse_row(self, row) -> Optional[HISRecord]:
        """解析 Excel 行"""
        row_dict = row.to_dict()

        patient_id = (
            row_dict.get('患者ID') or
            row_dict.get('patient_id') or
            row_dict.get('patientId')
        )

        if not patient_id:
            return None

        settlement_date = None
        date_fields = ['结算日期', 'settlement_date', '结算时间', 'date']
        for field in date_fields:
            if field in row_dict and row_dict[field]:
                settlement_date = self._parse_date(str(row_dict[field]))
                if settlement_date:
                    break

        if not settlement_date:
            return None

        amount = 0.0
        amount_fields = ['结算金额', 'settlement_amount', '金额', 'amount']
        for field in amount_fields:
            if field in row_dict and row_dict[field]:
                amount = self._parse_amount(str(row_dict[field]))
                break

        item_code = ""
        code_fields = ['项目编码', 'item_code', '项目代码', 'code']
        for field in code_fields:
            if field in row_dict and row_dict[field]:
                item_code = str(row_dict[field]).strip()
                break

        item_name = ""
        name_fields = ['项目名称', 'item_name', '项目', 'name']
        for field in name_fields:
            if field in row_dict and row_dict[field]:
                item_name = str(row_dict[field]).strip()
                break

        return HISRecord(
            patient_id=str(patient_id).strip(),
            patient_name=str(row_dict.get('患者姓名') or row_dict.get('patient_name') or row_dict.get('姓名') or '').strip(),
            settlement_date=settlement_date,
            settlement_amount=amount,
            item_code=item_code,
            item_name=item_name,
            item_category=str(row_dict.get('项目类别') or row_dict.get('category') or '').strip(),
            hospital_code=str(row_dict.get('医院编码') or row_dict.get('hospital_code') or '').strip(),
            department=str(row_dict.get('科室') or row_dict.get('department') or '').strip(),
            visit_id=str(row_dict.get('就诊ID') or row_dict.get('visit_id') or '').strip(),
            record_id=str(row_dict.get('记录ID') or row_dict.get('record_id') or '').strip()
        )

    def _parse_date(self, date_str: str) -> Optional[date]:
        """解析日期字符串"""
        if not date_str:
            return None

        date_str = str(date_str).strip()

        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y%m%d",
            "%Y年%m月%d日",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.date()
            except ValueError:
                continue

        try:
            import pandas as pd
            dt = pd.to_datetime(date_str)
            return dt.date()
        except Exception:
            pass

        return None

    def _parse_amount(self, amount_str: str) -> float:
        """解析金额字符串"""
        if not amount_str:
            return 0.0

        cleaned = str(amount_str).replace('¥', '').replace('￥', '').replace(',', '').strip()
        try:
            return float(cleaned)
        except ValueError:
            return 0.0


# Alias for backwards compatibility
HISReader = CSVHisReader


def read_his_data(file_path: str) -> List[HISRecord]:
    """
    读取 HIS 数据的便捷函数
    根据文件扩展名自动选择读取器

    Args:
        file_path: HIS 数据文件路径（支持 .csv, .json, .xlsx, .xls）

    Returns:
        HISRecord 列表
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == '.csv':
        reader = CSVHisReader()
    elif suffix == '.json':
        reader = JSONHisReader()
    elif suffix in ['.xlsx', '.xls']:
        reader = ExcelHisReader()
    else:
        raise ValueError(f"不支持的文件格式: {suffix}，支持: .csv, .json, .xlsx, .xls")

    return reader.read(file_path)


def read_his_data_chunked(file_path: str, chunk_size: int = 10000):
    """
    分块读取 HIS 数据的便捷函数（生成器模式，适用于大文件）

    Args:
        file_path: HIS 数据文件路径（支持 .csv, .json, .xlsx, .xls）
        chunk_size: 每块记录数

    Yields:
        List[HISRecord]: 分块记录列表
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == '.csv':
        reader = CSVHisReader()
    elif suffix == '.json':
        reader = JSONHisReader()
    elif suffix in ['.xlsx', '.xls']:
        reader = ExcelHisReader()
    else:
        raise ValueError(f"不支持的文件格式: {suffix}，支持: .csv, .json, .xlsx, .xls")

    return reader.read_chunked(file_path, chunk_size)


def get_memory_usage_mb() -> float:
    """
    获取当前进程的内存使用量（MB）

    Returns:
        内存使用量（MB）
    """
    try:
        import psutil
        process = psutil.Process()
        return process.memory_info().rss / (1024 * 1024)
    except ImportError:
        # 如果没有 psutil，使用 sys.getsizeof 估算
        import sys
        return sys.getsizeof([]) / (1024 * 1024)