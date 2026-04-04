import os
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import pandas as pd
from wordcloud import WordCloud
from collections import Counter
import jieba
from utils import logger


class VisualizationService:
    """可视化服务类"""
    
    def __init__(self):
        """初始化可视化服务"""
        self.current_dir = os.getcwd()
        self.font_path = os.path.join(self.current_dir, 'static', 'simhei.ttf')
        self._setup_font()
    
    def _setup_font(self):
        """设置中文字体"""
        if os.path.exists(self.font_path):
            try:
                prop = fm.FontProperties(fname=self.font_path)
                fm.fontManager.addfont(self.font_path)
                plt.rcParams['font.sans-serif'] = ['SimHei']  # 设置默认字体为SimHei
                plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
                logger.info("字体加载成功")
            except Exception as e:
                logger.error(f"字体加载失败: {e}")
        else:
            logger.error(f"字体文件 {self.font_path} 未找到，请检查文件路径。")
    
    def generate_visualizations(self, df, all_comments):
        """生成所有可视化图表"""
        # 生成词云
        self.generate_wordcloud(all_comments, 'static/wordcloud.png')

        # 生成情感分布图
        self.plot_sentiment_distribution(df)

        # 生成评分分布图
        self.plot_user_rating_distribution(df)

        # 生成评论时间趋势图
        self.plot_comment_time_trend(df)

        # 生成情感评分分布直方图
        self.plot_emotional_score_distribution(df)

        # 生成词频条形图
        self.plot_word_frequency_bar(all_comments)
    
    def generate_wordcloud(self, text, output_filename='static/wordcloud.png'):
        """生成词云"""
        try:
            if not text.strip():
                logger.warning("评论内容为空，无法生成词云。")
                return

            output_path = os.path.join(self.current_dir, output_filename)
            wordcloud = WordCloud(
                font_path=self.font_path,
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
    
    def plot_sentiment_distribution(self, df):
        """生成情感倾向分布图"""
        try:
            if df.empty or 'sentiment' not in df.columns:
                logger.warning("数据为空或缺少情感列，无法生成情感倾向分布图。")
                return

            sentiment_counts = df['sentiment'].value_counts()
            labels = sentiment_counts.index.tolist()
            sizes = sentiment_counts.values.tolist()
            colors = ['#66b3ff', '#ff9999', '#99ff99']  # 添加中性颜色

            plt.figure(figsize=(8, 8))
            plt.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=140)
            plt.title('情感倾向分布')
            plt.axis('equal')

            output_path = os.path.join(self.current_dir, 'static/情感倾向分布饼图.png')
            plt.savefig(output_path, dpi=150)
            plt.close()
            logger.info(f"情感倾向分布图已保存至 {output_path}")
        except Exception as e:
            logger.error(f"生成情感分布图失败: {e}")
    
    def plot_user_rating_distribution(self, df):
        """生成用户评分分布图"""
        try:
            if df.empty or 'user_score' not in df.columns:
                logger.warning("数据为空或缺少评分列，无法生成用户评分分布图。")
                return

            # 转换评分数据
            rating_map = {
                '力荐': 5,
                '推荐': 4,
                '还行': 3,
                '较差': 2,
                '很差': 1
            }

            df['rating_value'] = df['user_score'].map(rating_map).fillna(0)
            rating_counts = df['rating_value'].value_counts().sort_index()

            # 只保留有效评分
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

            output_path = os.path.join(self.current_dir, 'static/用户评分分布柱状图.png')
            plt.savefig(output_path, dpi=150)
            plt.close()
            logger.info(f"用户评分分布图已保存至 {output_path}")
        except Exception as e:
            logger.error(f"生成评分分布图失败: {e}")
    
    def plot_comment_time_trend(self, df):
        """生成评论时间趋势图"""
        try:
            if df.empty or 'comment_time' not in df.columns:
                logger.warning("数据为空或缺少评论时间列，无法生成评论时间趋势图。")
                return

            # 转换日期格式并提取月份
            df['date'] = pd.to_datetime(df['comment_time'].str.extract(r'(\d{4}-\d{2}-\d{2})')[0])
            df['month'] = df['date'].dt.to_period('M')

            # 按月统计评论数量
            monthly_counts = df.groupby('month').size()

            if monthly_counts.empty:
                logger.warning("没有有效的评论时间数据")
                return

            # 绘制折线图
            plt.figure(figsize=(12, 6))
            monthly_counts.plot(kind='line', marker='o', color='#1f77b4', linewidth=2)
            plt.title('评论时间趋势')
            plt.xlabel('时间')
            plt.ylabel('评论数量')
            plt.grid(True, linestyle='--', alpha=0.7)
            plt.tight_layout()

            output_path = os.path.join(self.current_dir, 'static/评论时间趋势图.png')
            plt.savefig(output_path, dpi=150)
            plt.close()
            logger.info(f"评论时间趋势图已保存至 {output_path}")
        except Exception as e:
            logger.error(f"生成评论时间趋势图失败: {e}")
    
    def plot_emotional_score_distribution(self, df):
        """生成情感评分分布直方图"""
        try:
            if df.empty or 'emotional_score' not in df.columns:
                logger.warning("数据为空或缺少情感评分列，无法生成情感评分分布图。")
                return

            # 绘制直方图
            plt.figure(figsize=(10, 6))
            plt.hist(df['emotional_score'], bins=20, color='#66b3ff', edgecolor='black', alpha=0.7)
            plt.title('情感评分分布')
            plt.xlabel('情感评分 (0-1)')
            plt.ylabel('评论数量')
            plt.grid(axis='y', linestyle='--', alpha=0.7)
            plt.tight_layout()

            output_path = os.path.join(self.current_dir, 'static/情感评分分布直方图.png')
            plt.savefig(output_path, dpi=150)
            plt.close()
            logger.info(f"情感评分分布直方图已保存至 {output_path}")
        except Exception as e:
            logger.error(f"生成情感评分分布图失败: {e}")
    
    def plot_word_frequency_bar(self, text):
        """生成词频条形图"""
        try:
            if not text.strip():
                logger.warning("文本内容为空，无法生成词频条形图。")
                return

            # 分词并统计词频
            words = jieba.lcut(text)
            word_counts = Counter(words)

            # 过滤停用词和单个字符
            filtered_counts = {word: count for word, count in word_counts.items()
                               if len(word) > 1 and not word.isdigit()}

            # 取前20个高频词
            top_words = sorted(filtered_counts.items(), key=lambda x: x[1], reverse=True)[:20]

            if not top_words:
                logger.warning("没有足够的高频词生成词频图")
                return

            words, counts = zip(*top_words)

            # 绘制条形图
            plt.figure(figsize=(12, 8))
            plt.barh(words, counts, color='#ff9999')
            plt.title('高频词TOP20')
            plt.xlabel('出现次数')
            plt.ylabel('词语')
            plt.gca().invert_yaxis()  # 反转Y轴使最高频词在顶部
            plt.grid(axis='x', linestyle='--', alpha=0.7)
            plt.tight_layout()

            output_path = os.path.join(self.current_dir, 'static/高频词TOP20条形图.png')
            plt.savefig(output_path, dpi=150, bbox_inches='tight')
            plt.close()
            logger.info(f"高频词TOP20条形图已保存至 {output_path}")
        except Exception as e:
            logger.error(f"生成词频条形图失败: {e}")
