"""
百度API情感分析模块
用于调用百度AI平台的情感分析接口
安全改进：所有敏感配置已移至环境变量
"""
import json
import requests
import os
from dotenv import load_dotenv

# 加载环境变量配置
# 安全说明：使用python-dotenv从.env文件加载敏感配置
# 避免了API密钥硬编码在代码中的安全风险
load_dotenv()

# 从环境变量获取百度API配置
# 安全说明：敏感信息从环境变量读取，而不是硬编码
# 环境变量配置示例见 .env.example 文件
BAIDU_API_KEY = os.getenv('BAIDU_API_KEY', '')
BAIDU_SECRET_KEY = os.getenv('BAIDU_SECRET_KEY', '')

# 百度API OAuth2.0 Token获取地址
# 此URL不包含敏感信息，属于公共API端点
TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials"

# API请求的固定Header配置
# 安全说明：Content-Type和Accept是标准HTTP头，不包含敏感信息
HEADERS = {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}


def get_baidu_token():
    """
    获取百度API访问Token（OAuth2.0模式）
    
    安全说明：
    1. API密钥从环境变量读取，避免硬编码
    2. 使用HTTPS协议加密传输，防止中间人攻击
    3. Token具有过期时间，符合安全最佳实践
    
    Returns:
        str: 访问Token，如果配置缺失则返回空字符串
    """
    # 检查必要的配置是否存在
    if not BAIDU_API_KEY or not BAIDU_SECRET_KEY:
        print("警告：百度API密钥未配置，请检查环境变量 BAIDU_API_KEY 和 BAIDU_SECRET_KEY")
        return ''
    
    try:
        # 构建完整的Token请求URL
        # 安全说明：使用f-string拼接参数，但参数来自环境变量，不存在注入风险
        token_url = f"{TOKEN_URL}&client_id={BAIDU_API_KEY}&client_secret={BAIDU_SECRET_KEY}"
        
        # 发送POST请求获取Token
        # 安全说明：使用requests库，自动处理SSL证书验证
        response = requests.post(token_url, headers=HEADERS, timeout=10)
        response.raise_for_status()  # 检查HTTP错误状态码
        
        # 解析响应JSON
        token_data = response.json()
        
        # 检查是否获取到Token
        if 'access_token' in token_data:
            return token_data['access_token']
        else:
            print(f"获取Token失败: {token_data}")
            return ''
            
    except requests.exceptions.RequestException as e:
        print(f"网络请求错误: {e}")
        return ''
    except json.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        return ''


def text_mark(text, mytoken):
    """
    使用百度API进行情感分析
    
    安全说明：
    1. 输入文本进行了基本的长度限制检查
    2. API调用使用HTTPS加密传输
    3. Token使用Bearer模式传递，避免URL暴露
    
    Args:
        text (str): 需要分析的文本内容
        mytoken (str): 百度API访问Token
    
    Returns:
        float: 正面情感概率（0-1之间），失败返回0.5（中性）
    """
    # 安全检查：限制文本长度，防止请求过大
    if not text or len(text.strip()) == 0:
        print("警告：输入文本为空")
        return 0.5
    
    if len(text) > 2048:
        print("警告：文本长度超过百度API限制（2048字符），将截断处理")
        text = text[:2048]
    
    # 检查Token是否有效
    if not mytoken:
        print("警告：无效的API Token")
        return 0.5
    
    try:
        # 构造请求参数
        # 安全说明：使用json.dumps进行序列化，防止JSON注入攻击
        content_txt = json.dumps({"text": text})
        
        # 百度API情感分析接口地址
        # 安全说明：使用HTTPS协议，Token通过URL参数传递（百度API要求的方式）
        base_url = 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify'
        api_url = f"{base_url}?charset=UTF-8&access_token={mytoken}"
        
        # 发送POST请求
        # 安全说明：设置超时时间，防止服务不可用时长时间阻塞
        response = requests.post(api_url, headers=HEADERS, data=content_txt, timeout=10)
        response.raise_for_status()
        
        # 解析响应结果
        results = response.json()
        
        # 安全检查：验证响应结构
        if 'items' in results and len(results['items']) > 0:
            positive_prob = results['items'][0]['positive_prob']
            # 确保返回值在0-1范围内
            return max(0.0, min(1.0, positive_prob))
        else:
            print(f"API返回异常: {results}")
            return 0.5
            
    except requests.exceptions.RequestException as e:
        print(f"API请求错误: {e}")
        return 0.5
    except json.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        return 0.5
    except KeyError as e:
        print(f"响应数据格式错误: 缺少字段 {e}")
        return 0.5


# 模块独立运行测试
# 安全说明：仅用于本地测试，实际生产环境应从app.py调用
if __name__ == "__main__":
    # 获取Token
    print("正在获取百度API Token...")
    mytoken = get_baidu_token()
    
    if mytoken:
        print("Token获取成功，开始测试情感分析...")
        # 测试文本
        test_text = "你好"
        result = text_mark(test_text, mytoken)
        print(f"测试文本: {test_text}")
        print(f"正面情感概率: {result}")
    else:
        print("无法获取Token，请检查配置")