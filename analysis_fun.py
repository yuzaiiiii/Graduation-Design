import json
import requests
import logging

logger = logging.getLogger(__name__)

BAIDU_API_CONFIG = {
    'client_id': 'ZllqfGQrCtufKKEVwKZl7qhV',
    'client_secret': 'gLUrIcrSSt2Et8bJx9nyVqZL1YV4tjGX',
    'token_url': 'https://aip.baidubce.com/oauth/2.0/token',
    'api_url': 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify'
}

HEADERS = {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}


def get_baidu_token():
    """
    获取百度API的访问token
    
    Returns:
        str: 访问token，如果失败返回空字符串
    """
    try:
        url = f"{BAIDU_API_CONFIG['token_url']}?grant_type=client_credentials&client_id={BAIDU_API_CONFIG['client_id']}&client_secret={BAIDU_API_CONFIG['client_secret']}"
        response = requests.post(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        token_data = response.json()
        return token_data.get('access_token', '')
    except Exception as e:
        logger.error(f"获取百度API token失败: {e}")
        return ''


def text_mark(text, token):
    """
    使用百度API进行情感分析
    
    Args:
        text (str): 待分析的文本
        token (str): 百度API访问token
    
    Returns:
        float: 正面情感概率（0-1），失败返回0.5
    """
    if not token:
        logger.warning("百度API token无效")
        return 0.5
    
    try:
        content_txt = json.dumps({"text": text})
        url = f"{BAIDU_API_CONFIG['api_url']}?charset=UTF-8&access_token={token}"
        
        response = requests.post(url, headers=HEADERS, data=content_txt, timeout=10)
        response.raise_for_status()
        results = response.json()
        
        if 'items' in results and results['items']:
            positive_prob = results['items'][0]['positive_prob']
            return positive_prob
        else:
            logger.warning(f"情感分析API返回异常: {results}")
            return 0.5
    except Exception as e:
        logger.error(f"情感分析API请求失败: {e}")
        return 0.5


if __name__ == "__main__":
    token = get_baidu_token()
    if token:
        result = text_mark("你好", token)
        print(f"情感分析结果: {result}")

