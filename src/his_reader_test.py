"""
HIS 读取器测试
"""
import csv
import json
import tempfile
from pathlib import Path
from datetime import date

import pytest

from his_reader import CSVHisReader, JSONHisReader, read_his_data
from models import HISRecord


class TestCSVHisReader:
    """CSV 读取器测试"""

    def test_read_csv_basic(self, tmp_path):
        """测试基本 CSV 读取"""
        csv_file = tmp_path / "test_his.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                '患者ID', '患者姓名', '结算日期', '结算金额', '项目编码', '项目名称', '科室'
            ])
            writer.writeheader()
            writer.writerow({
                '患者ID': 'P12345678',
                '患者姓名': '张三',
                '结算日期': '2024-01-15',
                '结算金额': '150.50',
                '项目编码': '310001',
                '项目名称': '一般医疗服务',
                '科室': '内科'
            })
            writer.writerow({
                '患者ID': 'P87654321',
                '患者姓名': '李四',
                '结算日期': '2024/01/16',
                '结算金额': '200',
                '项目编码': '310002',
                '项目名称': '检查费用',
                '科室': '外科'
            })

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        assert len(records) == 2
        assert records[0].patient_id == 'P12345678'
        assert records[0].patient_name == '张三'
        assert records[0].settlement_date == date(2024, 1, 15)
        assert records[0].settlement_amount == 150.50
        assert records[1].patient_id == 'P87654321'

    def test_read_csv_date_formats(self, tmp_path):
        """测试多种日期格式"""
        csv_file = tmp_path / "test_dates.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['患者ID', '结算日期', '结算金额'])
            writer.writeheader()
            writer.writerow({'患者ID': 'D1', '结算日期': '20240115', '结算金额': '100'})
            writer.writerow({'患者ID': 'D2', '结算日期': '2024年1月20日', '结算金额': '100'})

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        assert len(records) == 2
        assert records[0].settlement_date == date(2024, 1, 15)
        assert records[1].settlement_date == date(2024, 1, 20)

    def test_read_csv_missing_required_fields(self, tmp_path):
        """测试必填字段缺失"""
        csv_file = tmp_path / "test_missing.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['患者ID', '结算日期', '结算金额'])
            writer.writeheader()
            writer.writerow({'患者ID': 'M1', '结算日期': '', '结算金额': '100'})  # 缺少日期
            writer.writerow({'患者ID': '', '结算日期': '2024-01-15', '结算金额': '100'})  # 缺少患者ID

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        # 两条记录都因缺少必填字段被跳过
        assert len(records) == 0

    def test_read_csv_amount_parsing(self, tmp_path):
        """测试金额解析"""
        csv_file = tmp_path / "test_amount.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['患者ID', '结算日期', '结算金额'])
            writer.writeheader()
            writer.writerow({'患者ID': 'A1', '结算日期': '2024-01-15', '结算金额': '¥150.50'})
            writer.writerow({'患者ID': 'A2', '结算日期': '2024-01-15', '结算金额': '1,234.56'})
            writer.writerow({'患者ID': 'A3', '结算日期': '2024-01-15', '结算金额': '200'})

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        assert len(records) == 3
        assert records[0].settlement_amount == 150.50
        assert records[1].settlement_amount == 1234.56
        assert records[2].settlement_amount == 200


class TestJSONHisReader:
    """JSON 读取器测试"""

    def test_read_json_list_format(self, tmp_path):
        """测试列表格式 JSON"""
        json_file = tmp_path / "test_his.json"
        data = [
            {
                "patient_id": "P12345678",
                "patient_name": "张三",
                "settlement_date": "2024-01-15",
                "settlement_amount": 150.50,
                "item_code": "310001",
                "item_name": "一般医疗服务",
                "department": "内科"
            },
            {
                "patient_id": "P87654321",
                "patient_name": "李四",
                "settlement_date": "2024/01/16",
                "settlement_amount": 200,
                "item_code": "310002",
                "item_name": "检查费用",
                "department": "外科"
            }
        ]
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)

        reader = JSONHisReader()
        records = reader.read(str(json_file))

        assert len(records) == 2
        assert records[0].patient_id == 'P12345678'
        assert records[1].settlement_amount == 200

    def test_read_json_dict_format(self, tmp_path):
        """测试字典格式 JSON（带 data 包装）"""
        json_file = tmp_path / "test_his_dict.json"
        data = {
            "data": [
                {
                    "patient_id": "D123",
                    "settlement_date": "2024-01-15",
                    "settlement_amount": 100
                }
            ]
        }
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)

        reader = JSONHisReader()
        records = reader.read(str(json_file))

        assert len(records) == 1

    def test_read_json_alternate_field_names(self, tmp_path):
        """测试替代字段名"""
        json_file = tmp_path / "test_alt.json"
        data = [
            {
                "patientId": "ALT001",
                "settlementDate": "2024-01-15",
                "settlementAmount": 300,
                "itemCode": "310",
                "itemName": "测试项目"
            }
        ]
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)

        reader = JSONHisReader()
        records = reader.read(str(json_file))

        assert len(records) == 1
        assert records[0].patient_id == 'ALT001'


class TestReadHisData:
    """通用 read_his_data 函数测试"""

    def test_auto_select_csv(self, tmp_path):
        """测试自动选择 CSV 读取器"""
        csv_file = tmp_path / "auto.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['患者ID', '结算日期', '结算金额'])
            writer.writeheader()
            writer.writerow({'患者ID': 'A1', '结算日期': '2024-01-15', '结算金额': '100'})

        records = read_his_data(str(csv_file))
        assert len(records) == 1

    def test_auto_select_json(self, tmp_path):
        """测试自动选择 JSON 读取器"""
        json_file = tmp_path / "auto.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump([{"patient_id": "J1", "settlement_date": "2024-01-15", "settlement_amount": 100}], f)

        records = read_his_data(str(json_file))
        assert len(records) == 1

    def test_unsupported_format(self, tmp_path):
        """测试不支持的文件格式"""
        txt_file = tmp_path / "test.txt"
        txt_file.write_text("dummy")

        with pytest.raises(ValueError, match="不支持的文件格式"):
            read_his_data(str(txt_file))


class TestDataValidation:
    """数据验证测试"""

    def test_required_field_validation(self, tmp_path):
        """测试必填字段验证"""
        csv_file = tmp_path / "validation.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['患者ID', '结算日期', '结算金额'])
            writer.writeheader()
            writer.writerow({'患者ID': '', '结算日期': '2024-01-15', '结算金额': '100'})  # 空患者ID

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        # 空患者ID的记录应该被跳过
        assert len(records) == 0

    def test_field_mapping_variants(self, tmp_path):
        """测试字段名变体映射"""
        csv_file = tmp_path / "variants.csv"
        with open(csv_file, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['patient_id', 'patient_name', 'settlement_date', 'settlement_amount'])
            writer.writeheader()
            writer.writerow({
                'patient_id': 'V001',
                'patient_name': '王五',
                'settlement_date': '2024-01-15',
                'settlement_amount': '500'
            })

        reader = CSVHisReader()
        records = reader.read(str(csv_file))

        assert len(records) == 1
        assert records[0].patient_id == 'V001'
        assert records[0].patient_name == '王五'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])