import os
import re
import jieba
from snownlp import SnowNLP
from utils import logger


class TextProcessor:
    """文本处理服务类"""
    
    def load_stop_words(self, stop_words_file):
        """加载自定义停用词库"""
        try:
            stop_words_path = os.path.join(os.getcwd(), stop_words_file)
            if not os.path.exists(stop_words_path):
                logger.error(f"停用词库文件未找到: {stop_words_path}")
                return set()

            with open(stop_words_path, 'r', encoding='utf-8') as f:
                stopwords = set([line.strip() for line in f.readlines()])
                logger.info(f"加载了 {len(stopwords)} 个停用词")
                return stopwords
        except Exception as e:
            logger.error(f"加载停用词库时发生错误: {e}")
            return set()
    
    def tokenize_and_remove_stopwords(self, text, stop_words):
        """分词并去除停用词"""
        try:
            words = jieba.lcut(text)
            filtered_words = [word for word in words if word not in stop_words and len(word) > 1]  # 去除单个字符的词
            return ' '.join(filtered_words)
        except Exception as e:
            logger.error(f"分词错误: {e}")
            return text
    
    def clean_text(self, text):
        """清理文本数据"""
        try:
            # 去除HTML标签
            text = re.sub(r'<[^>]+>', '', text)
            # 去除特殊字符和标点符号
            text = re.sub(r'[^\w\s]', '', text)
            # 去除多余空白字符
            text = re.sub(r'\s+', ' ', text).strip()
            # 转换为小写
            text = text.lower()
            # 去除数字
            text = re.sub(r'\d+', '', text)
            return text
        except Exception as e:
            logger.error(f"文本清理错误: {e}")
            return text
    
    def analyze_sentiment(self, comment):
        """分析评论的情感"""
        try:
            s = SnowNLP(comment)
            sentiment_score = s.sentiments
            return '正面' if sentiment_score >= 0.5 else '负面'
        except Exception as e:
            logger.error(f"情感分析失败: {e}")
            return '中性'
    
    def get_emotional_score(self, comment):
        """获取情感评分"""
        try:
            s = SnowNLP(comment)
            return s.sentiments
        except Exception as e:
            logger.error(f"获取情感评分失败: {e}")
            return 0.5
    
    def get_baidu_token(self):
        """获取百度API token"""
        import requests
        import json
        from config import BAIDU_API_CONFIG
        
        url_token = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={BAIDU_API_CONFIG['client_id']}&client_secret={BAIDU_API_CONFIG['client_secret']}"
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}

        try:
            response = requests.post(url_token, headers=headers)
            response.raise_for_status()
            token_data = response.json()
            return token_data.get('access_token', '')
        except Exception as e:
            logger.error(f"获取百度API token失败: {e}")
            return ''
    
    def text_mark(self, text, mytoken):
        """使用百度API进行情感分析"""
        if not mytoken:
            logger.warning("百度API token无效")
            return 0.5

        import requests
        import json
        
        url = 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify?charset=UTF-8&access_token=' + mytoken
        payload = json.dumps({"text": text})

        try:
            response = requests.post(url, data=payload, headers={'Content-Type': 'application/json'})
            response.raise_for_status()
            result = response.json()

            if 'items' in result and result['items']:
                return result['items'][0]['positive_prob']
            else:
                logger.warning(f"情感分析API返回异常: {result}")
                return 0.5
        except Exception as e:
            logger.error(f"情感分析API请求失败: {e}")
            return 0.5
