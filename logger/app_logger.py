"""
日志管理模块
"""
import os
import logging
from logging.handlers import RotatingFileHandler
from config.settings import Config


def setup_logging():
    """
    设置日志系统
    """
    if not os.path.exists(Config.LOGS_DIR):
        os.makedirs(Config.LOGS_DIR)

    log_file = os.path.join(Config.LOGS_DIR, 'app.log')

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    file_handler = RotatingFileHandler(
        log_file, maxBytes=1024 * 1024 * 5, backupCount=5, encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


logger = setup_logging()
