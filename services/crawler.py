import time
import re
import os
import datetime
import threading
import pandas as pd
from DrissionPage import ChromiumPage
from utils import logger, douban_db_connection
from services.text_processor import TextProcessor
from services.visualization import VisualizationService


class CrawlerService:
    """爬虫服务类"""
    
    def __init__(self):
        """初始化爬虫服务"""
        self.text_processor = TextProcessor()
        self.visualization_service = VisualizationService()
        self.current_movie_name = ""
    
    def get_current_movie_name(self):
        """获取当前电影名称"""
        return self.current_movie_name
    
    def run_crawler(self, movie_url, num_pages):
        """启动爬虫线程"""
        thread = threading.Thread(target=lambda: self.main(movie_url, num_pages))
        thread.start()
        logger.info(f"启动爬虫线程: {movie_url}")
    
    def main(self, movie_url, num_pages):
        """爬虫主函数"""
        logger.info(f"开始爬取: {movie_url} (页数: {num_pages})")

        # 加载自定义停用词库
        stop_words = self.text_processor.load_stop_words('STOP_WORDS.txt')

        # 打开浏览器
        try:
            tab = ChromiumPage()
            tab.get(movie_url)
            tab.wait(2)
            logger.info("页面加载完成")
        except Exception as e:
            logger.error(f"浏览器初始化失败: {e}")
            return

        # 获取电影信息
        try:
            movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
            movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
            logger.info(f'电影名称: {movie_name} ({movie_year})')
            self.current_movie_name = f"{movie_name} ({movie_year})"
        except Exception as e:
            logger.error(f"获取电影信息失败: {e}")
            movie_name = "未知电影"
            movie_year = "未知年份"
            self.current_movie_name = "未知电影"

        try:
            movie_score = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/strong').text
            logger.info(f'豆瓣评分: {movie_score}')
        except Exception as e:
            logger.error(f"获取豆瓣评分失败: {e}")
            movie_score = "N/A"

        try:
            evaluators_count = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span').text
            logger.info(f'评价人数: {evaluators_count}')
        except Exception as e:
            logger.error(f"获取评价人数失败: {e}")
            evaluators_count = "N/A"

        # 获取电影ID
        try:
            url_ShortReview = tab.ele('x://*[@id="hot-comments"]/a').attr('href')
            parts = url_ShortReview.split('/')
            subject_index = parts.index('subject') if 'subject' in parts else -1

            if subject_index != -1 and len(parts) > subject_index + 1:
                movie_id = parts[subject_index + 1].split('?')[0].split('/')[0]
                logger.info(f"提取的电影ID: {movie_id}")
            else:
                logger.error("未找到有效的电影ID")
                movie_id = None
        except Exception as e:
            logger.error(f"获取短评链接失败: {e}")
            movie_id = None

        comments_list = []
        all_comments = ''

        if movie_id:
            for i in range(num_pages):
                try:
                    start = i * 20
                    page_url = f'https://movie.douban.com/subject/{movie_id}/comments?start={start}&limit=20&status=P&sort=new_score'
                    logger.info(f"爬取页面: {page_url}")

                    tab.get(page_url)
                    tab.wait(2)

                    comments = tab.eles('@class=comment')
                    logger.info(f"找到 {len(comments)} 条评论")

                    for tag_div in comments:
                        comment_data = self.process_comment(
                            tag_div, stop_words, movie_name, movie_year, 
                            movie_score, evaluators_count
                        )
                        if comment_data:
                            comments_list.append(comment_data)
                            all_comments += comment_data['comment_content'] + ' '
                except Exception as e:
                    logger.error(f"处理第 {i + 1} 页时出错: {e}")
                    continue

        # 关闭浏览器
        try:
            tab.quit()
            logger.info("浏览器已关闭")
        except:
            pass

        # 处理爬取结果
        if comments_list:
            df = pd.DataFrame(comments_list)
            csv_path = os.path.join(os.getcwd(), '豆瓣短评.csv')
            df.to_csv(csv_path, index=False, encoding='utf-8-sig')
            logger.info(f'数据保存成功: {csv_path}')

            # 存储到数据库
            self.save_to_database(df, movie_name)

            # 生成可视化图表
            self.visualization_service.generate_visualizations(df, all_comments)
        else:
            logger.warning("未抓取到任何评论数据")

        logger.info("爬取完成")
    
    def process_comment(self, tag_div, stop_words, movie_name, movie_year, movie_score, evaluators_count):
        """处理单条评论"""
        try:
            # 获取评论内容
            comment_content = tag_div.ele('@class=comment-content').text
            logger.debug(f"评论内容: {comment_content[:30]}...")

            # 获取用户评分
            try:
                user_rating = tag_div.ele('@class^=allstar', timeout=1).attr('title')
            except:
                user_rating = '未评'

            # 获取评论时间
            try:
                comment_time = tag_div.ele('@class=comment-time', timeout=1).text
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # 清理和分词
            cleaned_comments = self.text_processor.clean_text(comment_content)
            tokenized_comments = self.text_processor.tokenize_and_remove_stopwords(cleaned_comments, stop_words)

            # 情感分析
            sentiment = self.text_processor.analyze_sentiment(tokenized_comments)

            # 情感评分（使用SnowNLP）
            try:
                emotional_score = self.text_processor.get_emotional_score(tokenized_comments)
            except:
                emotional_score = 0.5

            return {
                'movie_name': movie_name,
                'release_year': movie_year,
                'total_score': f"{movie_score}分",
                'number_of_evaluators': f"{evaluators_count}人已评价",
                'user_score': user_rating,
                'comment_content': tokenized_comments,
                'comment_time': comment_time,
                'sentiment': sentiment,
                'emotional_score': emotional_score
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None
    
    def save_to_database(self, df, movie_name):
        """保存数据到数据库"""
        # 创建数据库（如果不存在）
        connection = douban_db_connection.get_connection()
        if not connection:
            return

        try:
            cursor = connection.cursor()
            create_db_query = "CREATE DATABASE IF NOT EXISTS douban_reviews"
            cursor.execute(create_db_query)
            connection.commit()
            logger.info("数据库创建成功")
        except Exception as e:
            logger.error(f"创建数据库错误: {e}")
            return

        # 重新连接到新数据库
        from utils import DatabaseConnection
        douban_conn = DatabaseConnection(db_type='douban')
        connection = douban_conn.get_connection()
        if not connection:
            return

        # 创建表
        table_name = self.create_movie_table(connection, movie_name)

        # 插入数据
        data_to_insert = df.to_dict('records')
        if data_to_insert:
            try:
                cursor = connection.cursor()
                # 获取列名
                columns = ', '.join(data_to_insert[0].keys())
                # 创建占位符
                placeholders = ', '.join(['%s'] * len(data_to_insert[0]))

                # 创建插入语句
                insert_query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

                # 准备数据
                values = [tuple(row.values()) for row in data_to_insert]

                # 执行插入
                cursor.executemany(insert_query, values)
                connection.commit()
                logger.info(f"成功插入 {len(data_to_insert)} 条数据到 {table_name}")
            except Exception as e:
                logger.error(f"插入数据错误: {e}")
                if data_to_insert:
                    logger.error(f"错误数据示例: {data_to_insert[0]}")
    
    def create_movie_table(self, connection, movie_name):
        """创建电影评论表"""
        # 清理表名中的特殊字符
        safe_movie_name = re.sub(r'[^\w\s]', '', movie_name).replace(' ', '_')[:50]
        table_name = f"reviews_{safe_movie_name}"

        create_table_query = f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
          id INT AUTO_INCREMENT PRIMARY KEY,
          movie_name VARCHAR(255) NOT NULL,
          release_year VARCHAR(50) NOT NULL,
          total_score VARCHAR(50) NOT NULL,
          number_of_evaluators VARCHAR(50) NOT NULL,
          user_score VARCHAR(50) NOT NULL,
          comment_content TEXT NOT NULL,
          comment_time VARCHAR(50) NOT NULL,
          sentiment VARCHAR(10) NOT NULL,
          emotional_score FLOAT NOT NULL
        ) ENGINE = InnoDB;
        """

        try:
            cursor = connection.cursor()
            cursor.execute(create_table_query)
            connection.commit()
            logger.info(f"创建表: {table_name}")
        except Exception as e:
            logger.error(f"创建表错误: {e}")

        return table_name


# 创建爬虫服务实例
crawler_service = CrawlerService()
