import pandas as pd
import jieba
import os
import logging

logger = logging.getLogger(__name__)


def load_stop_words(stop_words_file='STOP_WORDS.txt'):
    """
    加载自定义停用词库
    
    Args:
        stop_words_file (str): 停用词文件路径
    
    Returns:
        set: 停用词集合
    """
    try:
        if not os.path.exists(stop_words_file):
            logger.warning(f"停用词库文件未找到: {stop_words_file}，使用默认停用词")
            return get_default_stop_words()
        
        with open(stop_words_file, 'r', encoding='utf-8') as f:
            stopwords = set([line.strip() for line in f.readlines()])
            logger.info(f"加载了 {len(stopwords)} 个停用词")
            return stopwords
    except Exception as e:
        logger.error(f"加载停用词库时发生错误: {e}，使用默认停用词")
        return get_default_stop_words()


def get_default_stop_words():
    """
    获取默认停用词集合
    
    Returns:
        set: 默认停用词集合
    """
    return set([
        '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上',
        '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这',
        '上面', '下面', '起来', '我们', '因为', '所以', '你们', '现在', '把', '还', '过', '时',
        '能', '来', '刚', '只', '最', '可', '后', '那', '出', '又', '地', '于', '以', '就', '之',
        '然', '后', '从', '下', '好', '再', '些', '所', '如', '而', '然', '当', '同', '但', '相'
    ])


def load_data(file_path):
    """
    加载CSV文件
    
    Args:
        file_path (str): CSV文件路径
    
    Returns:
        pandas.DataFrame: 加载的数据
    """
    try:
        return pd.read_csv(file_path)
    except Exception as e:
        logger.error(f"加载数据失败: {e}")
        return None


def tokenize_and_remove_stopwords(text, stop_words):
    """
    分词并去除停用词
    
    Args:
        text (str): 待处理文本
        stop_words (set): 停用词集合
    
    Returns:
        str: 处理后的文本
    """
    try:
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in stop_words and len(word) > 1]
        return ' '.join(filtered_words)
    except Exception as e:
        logger.error(f"分词错误: {e}")
        return text


def process_dataframe(df, column_name, stop_words):
    """
    处理DataFrame中的某一列
    
    Args:
        df (pandas.DataFrame): 数据框
        column_name (str): 要处理的列名
        stop_words (set): 停用词集合
    
    Returns:
        pandas.DataFrame: 处理后的数据框
    """
    if df is None or column_name not in df.columns:
        logger.error(f"数据框为空或列 {column_name} 不存在")
        return df
    
    try:
        df[column_name] = df[column_name].apply(lambda x: tokenize_and_remove_stopwords(str(x), stop_words))
        return df
    except Exception as e:
        logger.error(f"处理数据框失败: {e}")
        return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    file_path = '豆瓣短评.csv'
    
    data = load_data(file_path)
    if data is not None:
        stop_words = load_stop_words()
        
        if 'comment_content' in data.columns:
            processed_data = process_dataframe(data, 'comment_content', stop_words)
            
            print(processed_data.head())
            
            output_path = 'processed_data.csv'
            processed_data.to_csv(output_path, index=False)
            print(f"处理后的数据已保存到 {output_path}")
        else:
            logger.error("数据中没有 'comment_content' 列")


