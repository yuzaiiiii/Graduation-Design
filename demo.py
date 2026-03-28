import pandas as pd

# 自定义停用词库
stop_words = set([
    '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上',
    '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这',
    '上面', '下面', '起来', '我们', '因为', '所以', '你们', '现在', '把', '还', '过', '时',
    '能', '来', '刚', '只', '最', '可', '后', '那', '出', '又', '地', '于', '以', '就', '之',
    '然', '后', '从', '下', '好', '再', '些', '所', '如', '而', '然', '当', '同', '但', '相'
])


def load_data(file_path):
    """加载CSV文件"""
    return pd.read_csv(file_path)


def tokenize_and_remove_stopwords(text, stop_words):
    """分词并去除停用词"""
    words = text.split()
    filtered_words = [word for word in words if word not in stop_words]
    return ' '.join(filtered_words)


def process_dataframe(df, column_name, stop_words):
    """处理DataFrame中的某一列"""
    df[column_name] = df[column_name].apply(lambda x: tokenize_and_remove_stopwords(x, stop_words))
    return df


if __name__ == "__main__":
    # CSV文件路径
    file_path = 'data.csv'

    # 加载数据
    data = load_data(file_path)

    # 假设我们要处理的列名为'text'
    processed_data = process_dataframe(data, 'text', stop_words)

    # 输出处理后的数据
    print(processed_data.head())

    # 将处理后的数据保存到新的CSV文件
    processed_data.to_csv('processed_data.csv', index=False)


