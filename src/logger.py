"""
日志模块：提供结构化日志系统，支持 DEBUG/INFO/WARNING/ERROR 级别
"""
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional


class LogFormatter(logging.Formatter):
    """自定义日志格式化器"""

    # 颜色代码
    COLORS = {
        'DEBUG': '\033[36m',     # 青色
        'INFO': '\033[32m',      # 绿色
        'WARNING': '\033[33m',   # 黄色
        'ERROR': '\033[31m',     # 红色
        'CRITICAL': '\033[35m',  # 紫色
        'RESET': '\033[0m',      # 重置
    }

    def __init__(self, use_color: bool = True):
        super().__init__()
        self.use_color = use_color

    def format(self, record):
        if self.use_color and sys.stderr.isatty():
            levelname = record.levelname
            if levelname in self.COLORS:
                record.levelname = f"{self.COLORS[levelname]}{levelname}{self.COLORS['RESET']}"
        return super().format(record)


def setup_logger(
    name: str,
    log_dir: Optional[str] = None,
    level: int = logging.INFO,
    log_to_console: bool = True,
    log_to_file: bool = True,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    use_color: bool = True
) -> logging.Logger:
    """
    设置日志记录器

    Args:
        name: 日志记录器名称
        log_dir: 日志文件目录，None 则不写文件
        level: 日志级别
        log_to_console: 是否输出到控制台
        log_to_file: 是否输出到文件
        max_bytes: 单个日志文件最大字节数
        backup_count: 保留的备份文件数量
        use_color: 是否使用颜色（仅控制台）

    Returns:
        logging.Logger: 配置好的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.handlers.clear()

    # 格式化器
    file_formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_formatter = LogFormatter(use_color=use_color)
    console_formatter._fmt = '%(asctime)s | %(levelname)-8s | %(message)s'

    # 控制台处理器
    if log_to_console:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(level)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    # 文件处理器（按大小轮转）
    if log_to_file and log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)

        file_handler = logging.handlers.RotatingFileHandler(
            log_path / f"{name}.log",
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    获取日志记录器（简化版本，使用默认配置）

    Args:
        name: 日志记录器名称

    Returns:
        logging.Logger: 日志记录器
    """
    return logging.getLogger(name)


class ErrorRecoveryAdvice:
    """错误恢复建议生成器"""

    # 错误类型 -> 建议映射
    ERRORS = {
        'OCR': [
            ("图片模糊或不清晰", "请尝试提高图片分辨率或重新扫描"),
            ("文字遮挡", "请确保扣款单完整可见，无水印遮挡"),
            ("格式不识别", "请确认扣款单为支持的图片格式（JPG/PNG/PDF）"),
        ],
        'ALIGNMENT': [
            ("找不到对应的 HIS 记录", "请检查患者ID和结算日期是否正确"),
            ("多条可能的匹配记录", "请确认扣款单上的患者信息与 HIS 系统一致"),
            ("对齐失败", "请检查 HIS 数据文件格式是否正确"),
        ],
        'RULE_ENGINE': [
            ("医保目录查询失败", "请检查 insurance_catalog.yaml 配置文件是否存在"),
            ("评分异常", "请检查扣款记录的必填字段是否完整"),
        ],
        'LLM': [
            ("API 调用失败", "请检查 ANTHROPIC_API_KEY 环境变量是否设置正确"),
            ("API 限流", "请稍后重试或联系管理员调整限流配置"),
            ("模型不可用", "请检查 Anthropic API 服务状态"),
        ],
        'FILE': [
            ("文件不存在", "请检查文件路径是否正确"),
            ("文件读取失败", "请检查文件权限或文件是否被其他程序占用"),
            ("文件格式错误", "请确保文件格式符合要求（CSV/JSON/Excel）"),
        ],
    }

    @classmethod
    def get_advice(cls, error_type: str, error_msg: str) -> str:
        """
        获取错误恢复建议

        Args:
            error_type: 错误类型（OCR/ALIGNMENT/RULE_ENGINE/LLM/FILE）
            error_msg: 错误信息

        Returns:
            str: 恢复建议
        """
        if error_type not in cls.ERRORS:
            return "请查看日志获取详细错误信息，或联系技术支持"

        suggestions = cls.ERRORS[error_type]
        return f"{suggestions[0][0]}：{suggestions[0][1]}"


# 默认日志目录
DEFAULT_LOG_DIR = Path(__file__).parent.parent / "logs"


def configure_root_logger(
    level: int = logging.INFO,
    log_dir: Optional[str] = None
) -> logging.Logger:
    """
    配置根日志记录器

    Args:
        level: 日志级别
        log_dir: 日志目录，None 则使用默认目录

    Returns:
        logging.Logger: 根日志记录器
    """
    if log_dir is None:
        log_dir = DEFAULT_LOG_DIR

    logger = setup_logger(
        name="insurance-deduction",
        log_dir=str(log_dir) if log_dir else None,
        level=level,
        log_to_console=True,
        log_to_file=True if log_dir else False,
        use_color=True
    )

    return logger


# 初始化根日志记录器（模块级别）
_root_logger_initialized = False


def init_logger_ifNeeded():
    """延迟初始化根日志记录器"""
    global _root_logger_initialized
    if not _root_logger_initialized:
        configure_root_logger()
        _root_logger_initialized = True


if __name__ == "__main__":
    # 测试日志模块
    logger = setup_logger("test", log_dir="test_logs", level=logging.DEBUG)
    logger.debug("这是 debug 消息")
    logger.info("这是 info 消息")
    logger.warning("这是 warning 消息")
    logger.error("这是 error 消息")

    advice = ErrorRecoveryAdvice.get_advice("OCR", "图片模糊")
    print(f"恢复建议: {advice}")