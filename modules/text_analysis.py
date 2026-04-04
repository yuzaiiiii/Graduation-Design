"""
文本处理和分析模块
"""
import re
import jieba
from snownlp import SnowNLP
from config.settings import Config
from logger.app_logger import logger


def load_stop_words():
    """
    加载自定义停用词库
    """
    try:
        if not Config.STOP_WORDS_FILE or not Config.STOP_WORDS_FILE:
            logger.error("停用词库文件未找到")
            return set()

        with open(Config.STOP_WORDS_FILE, 'r', encoding='utf-8') as f:
            stopwords = set([line.strip() for line in f.readlines()])
            logger.info(f"加载了 {len(stopwords)} 个停用词")
            return stopwords
    except Exception as e:
        logger.error(f"加载停用词库时发生错误: {e}")
        return set()


def tokenize_and_remove_stopwords(text, stop_words):
    """
    分词并去除停用词
    """
    try:
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in stop_words and len(word) > 1]
        return ' '.join(filtered_words)
    except Exception as e:
        logger.error(f"分词错误: {e}")
        return text


def clean_text(text):
    """
    清理文本数据
    """
    try:
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        text = text.lower()
        text = re.sub(r'\d+', '', text)
        return text
    except Exception as e:
        logger.error(f"文本清理错误: {e}")
        return text


def analyze_sentiment(comment):
    """
    分析评论的情感
    """
    try:
        s = SnowNLP(comment)
        sentiment_score = s.sentiments
        return '正面' if sentiment_score >= 0.5 else '负面'
    except Exception as e:
        logger.error(f"情感分析失败: {e}")
        return '中性'


def get_emotional_score(text):
    """
    获取情感评分
    """
    try:
        s = SnowNLP(text)
        return s.sentiments
    except Exception as e:
        logger.error(f"获取情感评分失败: {e}")
        return 0.5
