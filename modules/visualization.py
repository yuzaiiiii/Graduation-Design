"""
数据可视化模块
"""
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from wordcloud import WordCloud
from collections import Counter
import jieba
from config.settings import Config
from logger.app_logger import logger


def setup_font():
    """
    设置中文字体
    """
    if os.path.exists(Config.FONT_PATH):
        try:
            prop = fm.FontProperties(fname=Config.FONT_PATH)
            fm.fontManager.addfont(Config.FONT_PATH)
            plt.rcParams['font.sans-serif'] = ['SimHei']
            plt.rcParams['axes.unicode_minus'] = False
            logger.info("字体加载成功")
            return True
        except Exception as e:
            logger.error(f"字体加载失败: {e}")
            return False
    else:
        logger.error(f"字体文件 {Config.FONT_PATH} 未找到")
        return False


def generate_wordcloud(text, output_filename='wordcloud.png'):
    """
    生成词云
    """
    try:
        if not text.strip():
            logger.warning("评论内容为空，无法生成词云")
            return

        output_path = os.path.join(Config.STATIC_DIR, output_filename)
        wordcloud = WordCloud(
            font_path=Config.FONT_PATH,
            width=800,
            height=400,
            background_color='white',
            max_words=200
        ).generate(text)

        plt.figure(figsize=(10, 5))
        plt.imshow(wordcloud, interpolation='bilinear')
        plt.axis('off')
        plt.tight_layout()
        plt.savefig(output_path, bbox_inches='tight', dpi=150)
        plt.close()
        logger.info(f"词云已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成词云失败: {e}")


def plot_sentiment_distribution(df):
    """
    生成情感倾向分布图
    """
    try:
        if df.empty or 'sentiment' not in df.columns:
            logger.warning("数据为空或缺少情感列，无法生成情感倾向分布图")
            return

        sentiment_counts = df['sentiment'].value_counts()
        labels = sentiment_counts.index.tolist()
        sizes = sentiment_counts.values.tolist()
        colors = ['#66b3ff', '#ff9999', '#99ff99']

        plt.figure(figsize=(8, 8))
        plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=140)
        plt.title('情感倾向分布')
        plt.axis('equal')

        output_path = os.path.join(Config.STATIC_DIR, '情感倾向分布饼图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"情感倾向分布图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成情感分布图失败: {e}")


def plot_user_rating_distribution(df):
    """
    生成用户评分分布图
    """
    try:
        if df.empty or 'user_score' not in df.columns:
            logger.warning("数据为空或缺少评分列，无法生成用户评分分布图")
            return

        rating_map = {
            '力荐': 5,
            '推荐': 4,
            '还行': 3,
            '较差': 2,
            '很差': 1
        }

        df['rating_value'] = df['user_score'].map(rating_map).fillna(0)
        rating_counts = df['rating_value'].value_counts().sort_index()
        rating_counts = rating_counts[rating_counts.index > 0]

        if rating_counts.empty:
            logger.warning("没有有效的评分数据")
            return

        plt.figure(figsize=(10, 6))
        rating_counts.plot(kind='bar', color=['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#c2c2f0'])
        plt.xlabel('用户评分')
        plt.ylabel('评论数量')
        plt.title('用户评分分布')
        plt.xticks(ticks=range(len(rating_counts)),
                   labels=[f"{int(i)}星" for i in rating_counts.index],
                   rotation=0)
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(Config.STATIC_DIR, '用户评分分布柱状图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"用户评分分布图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评分分布图失败: {e}")


def plot_comment_time_trend(df):
    """
    生成评论时间趋势图
    """
    try:
        if df.empty or 'comment_time' not in df.columns:
            logger.warning("数据为空或缺少评论时间列，无法生成评论时间趋势图")
            return

        df['date'] = df['comment_time'].str.extract(r'(\d{4}-\d{2}-\d{2})')[0]
        df['date'] = df['date'].astype('datetime64[ns]')
        df['month'] = df['date'].dt.to_period('M')

        monthly_counts = df.groupby('month').size()

        if monthly_counts.empty:
            logger.warning("没有有效的评论时间数据")
            return

        plt.figure(figsize=(12, 6))
        monthly_counts.plot(kind='line', marker='o', color='#1f77b4', linewidth=2)
        plt.title('评论时间趋势')
        plt.xlabel('时间')
        plt.ylabel('评论数量')
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(Config.STATIC_DIR, '评论时间趋势图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"评论时间趋势图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成评论时间趋势图失败: {e}")


def plot_emotional_score_distribution(df):
    """
    生成情感评分分布直方图
    """
    try:
        if df.empty or 'emotional_score' not in df.columns:
            logger.warning("数据为空或缺少情感评分列，无法生成情感评分分布图")
            return

        plt.figure(figsize=(10, 6))
        plt.hist(df['emotional_score'], bins=20, color='#66b3ff', edgecolor='black', alpha=0.7)
        plt.title('情感评分分布')
        plt.xlabel('情感评分 (0-1)')
        plt.ylabel('评论数量')
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(Config.STATIC_DIR, '情感评分分布直方图.png')
        plt.savefig(output_path, dpi=150)
        plt.close()
        logger.info(f"情感评分分布直方图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成情感评分分布图失败: {e}")


def plot_word_frequency_bar(text):
    """
    生成词频条形图
    """
    try:
        if not text.strip():
            logger.warning("文本内容为空，无法生成词频条形图")
            return

        words = jieba.lcut(text)
        word_counts = Counter(words)

        filtered_counts = {word: count for word, count in word_counts.items()
                           if len(word) > 1 and not word.isdigit()}

        top_words = sorted(filtered_counts.items(), key=lambda x: x[1], reverse=True)[:20]

        if not top_words:
            logger.warning("没有足够的高频词生成词频图")
            return

        words, counts = zip(*top_words)

        plt.figure(figsize=(12, 8))
        plt.barh(words, counts, color='#ff9999')
        plt.title('高频词TOP20')
        plt.xlabel('出现次数')
        plt.ylabel('词语')
        plt.gca().invert_yaxis()
        plt.grid(axis='x', linestyle='--', alpha=0.7)
        plt.tight_layout()

        output_path = os.path.join(Config.STATIC_DIR, '高频词TOP20条形图.png')
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()
        logger.info(f"高频词TOP20条形图已保存至 {output_path}")
    except Exception as e:
        logger.error(f"生成词频条形图失败: {e}")


def generate_all_visualizations(df, all_comments):
    """
    生成所有可视化图表
    """
    setup_font()
    generate_wordcloud(all_comments)
    plot_sentiment_distribution(df)
    plot_user_rating_distribution(df)
    plot_comment_time_trend(df)
    plot_emotional_score_distribution(df)
    plot_word_frequency_bar(all_comments)
