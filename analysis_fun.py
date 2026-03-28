import json
import requests
import os
from dotenv import load_dotenv

load_dotenv()

client_id = os.getenv('BAIDU_API_KEY')
client_secret = os.getenv('BAIDU_SECRET_KEY')

url_token = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={client_id}&client_secret={client_secret}"

# 函数传参，固定值
payload = ""
headers = {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
}

response = requests.request("POST", url_token, headers=headers, data=payload)

mytoken = response.json()["access_token"]



def text_mark(str, mytoken):

    #函数输入文本的json格式，用于接收文本。并转化为json
    content_txt = json.dumps({
        "text": str
    })

    #根据官网获取的api接口地址，拼接对应参数
    url1 = 'https://aip.baidubce.com/rpc/2.0/nlp/v1/sentiment_classify'
    myurl = url1 + '?charset=UTF-8&access_token=' + mytoken

    #发起请求，提取关键信息
    results = requests.post(myurl, headers=headers, data=content_txt).json()
    positive_prob = results['items'][0]['positive_prob']
    input_text = results['text']

    # 输出文本和可视化呈现
    print(positive_prob)
    return positive_prob
text_mark("你好",mytoken)

