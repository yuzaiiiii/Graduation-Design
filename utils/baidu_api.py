"""
百度API工具模块
"""
import json
import requests
from config.settings import Config
from logger.app_logger import logger


def get_baidu_token():
    """
    获取百度API token
    """
    url_token = "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={}&client_secret={}".format(
        Config.BAIDU_API_CONFIG['client_id'],
        Config.BAIDU_API_CONFIG['client_secret']
    )
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}

    try:
        response = requests.post(url_token, headers=headers)
        response.raise_for_status()
        token_data = response.json()
        return token_data.get('access_token', '')
    except Exception as e:
        logger.error(f"获取百度API token失败: {e}")
        return ''


def text_mark(text, mytoken):
    """
    使用百度API进行情感分析
    """
    if not mytoken:
        logger.warning("百度API token无效")
        return 0.5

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
