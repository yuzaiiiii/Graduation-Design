"""
演示脚本
"""
from utils.baidu_api import get_baidu_token, text_mark


def main():
    """
    主函数
    """
    mytoken = get_baidu_token()
    if mytoken:
        result = text_mark("你好", mytoken)
        print(f"情感分析结果: {result}")
    else:
        print("无法获取百度API token")


if __name__ == "__main__":
    main()
