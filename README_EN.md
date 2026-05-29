# Medical Insurance Deduction OCR Dispute Ledger Generator

## Project Overview

Medical Insurance Deduction OCR Dispute Ledger Generator — performs OCR recognition on paper/scanned medical insurance deduction notices, aligns them with HIS settlement data, and automatically generates dispute ledgers (appeal feasibility score + draft appeal reasons), freeing medical insurance office staff from manual line-by-line verification.

## Core Features

- **Image Preprocessing + OCR Layer**: Grayscale, denoising, skew correction, PaddleOCR text recognition
- **Data Adaptation Layer**: Deduction notice field extraction + HIS settlement data reading (CSV/JSON/Excel) + intelligent alignment engine
- **Rule Engine**: Medical insurance catalog lookup, indication checking, appeal feasibility scoring (0-100)
- **LLM Assistance Layer**: Optional integration, generates natural language draft appeal reasons for high-feasibility cases
- **Ledger Generation Layer**: CSV export + HTML visualization report (by department/score/amount distribution)
- **CLI Color Interface**: Rich + Click for guided operation workflows
- **Web Visualization Interface**: FastAPI + Chart.js for report viewing and filtering

## Tech Stack

- Python 3.10+
- PaddleOCR (OCR recognition)
- OpenCV + Pillow (image preprocessing)
- Pandas (data processing)
- Click + Rich (CLI interface)
- FastAPI + Jinja2 (Web service)
- Anthropic API (LLM assistance, optional)

## Quick Start

### Environment Requirements

- Python 3.10+
- Node.js 18+ (optional, for Web service)

### Install Dependencies

```bash
cd insurance-deduction-ocr-ledger
pip install -r requirements.txt
```

### CLI Usage

```bash
# Basic usage
python main.py --image deduciton.png --his-data his.csv --output ./output

# Enable LLM appeal reason generation
python main.py --image deduciton.png --his-data his.csv --output ./output --use-llm

# Batch processing
python main.py --batch ./images/ --his-data his.csv --output ./output
```

### Web Service

```bash
cd web
uvicorn main:app --reload
# Visit http://localhost:8000 to view the interface
```

## Project Structure

```
insurance-deduction-ocr-ledger/
├── data/                    # Sample data and mock data generator
├── src/                     # Core source code
│   ├── models.py           # Data models
│   ├── config.py           # Configuration file
│   ├── preprocessor.py     # Image preprocessing
│   ├── ocr_engine.py       # OCR engine
│   ├── field_extractor.py   # Field extraction
│   ├── his_reader.py       # HIS data reader
│   ├── alignment_engine.py # Alignment engine
│   ├── rule_engine.py      # Rule engine
│   ├── llm_helper.py       # LLM helper
│   ├── ledger_exporter.py  # Ledger exporter
│   ├── html_report_generator.py # HTML report generator
│   └── cli.py              # CLI entry point
├── templates/              # Jinja2 templates
├── web/                    # Web service
└── README.md
```

## Configuration

### Field Mapping Configuration

The project supports adapting to different regional medical insurance bureau deduction notice formats via YAML configuration files. The configuration file is located at `src/config.py`, where you can customize field mapping rules.

### Medical Insurance Catalog

The local mock medical insurance catalog is located at `data/insurance_catalog.yaml`, which can be replaced with actual medical insurance catalog data as needed.

## FAQ

### OCR Recognition Failed
- Check image clarity, ensure text is legible
- Try adjusting image preprocessing parameters (grayscale, denoising)
- Confirm image format is PNG/JPG/PDF

### Alignment Failed
- Check required fields in HIS data (Patient ID, Settlement Date, Item Code)
- Confirm Patient ID format is consistent
- Check log files to locate specific issues

### LLM Not Available
- Project has built-in mock mode, returns preset reason drafts without API key
- Configure API key via environment variable `ANTHROPIC_API_KEY`

## CLI Usage Guide

### Command Line Arguments

```bash
# Basic parameters
--image FILE          # Deduction notice image path (supports PNG/JPG/PDF)
--his-data FILE       # HIS data file path (supports CSV/JSON/Excel)
--output DIR          # Output directory path

# Optional parameters
--format [csv|html|both]  # Output format, defaults to both
--use-llm            # Enable LLM-assisted appeal reason generation
--batch DIR          # Batch processing mode, specify image directory
--large-file         # Enable large file processing mode (chunked reading)
--config FILE        # Specify config file path
--verbose            # Show detailed logs
```

### Usage Examples

```bash
# Basic OCR + alignment workflow
python main.py --image data/mock_deduction_sample.png --his-data data/mock_his_data.csv --output ./output

# Generate CSV ledger
python main.py --image deduction.png --his-data his.csv --output ./output --format csv

# Generate HTML report
python main.py --image deduction.png --his-data his.csv --output ./output --format html

# Enable LLM appeal reason generation
python main.py --image deduction.png --his-data his.csv --output ./output --use-llm

# Batch process multiple deduction notices
python main.py --batch ./images/ --his-data his.csv --output ./batch_output

# Large file processing mode
python main.py --image deduction.png --his-data large_his.csv --output ./output --large-file

# Detailed log mode
python main.py --image deduction.png --his-data his.csv --output ./output --verbose
```

### Guided Operation

When run without parameters, the CLI will start a guided operation flow, prompting users to input step by step:

1. Enter deduction notice image path
2. Enter HIS data file path
3. Select output format
4. Choose whether to enable LLM
5. Confirm and execute

```bash
python main.py
```

### Example Scripts

The project provides three example scripts in the `examples/` directory:

- `examples/basic_usage.sh` - Basic usage example
- `examples/with_llm.sh` - LLM mode example
- `examples/batch_process.sh` - Batch processing example

```bash
# Run basic example
bash examples/basic_usage.sh

# Run LLM example
ANTHROPIC_API_KEY=your_key bash examples/with_llm.sh

# Run batch processing example
bash examples/batch_process.sh
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
