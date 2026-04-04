"""
爬虫模块
"""
import os
import datetime
import pandas as pd
from DrissionPage import ChromiumPage
from config.settings import Config
from logger.app_logger import logger
from modules.text_analysis import load_stop_words, clean_text, tokenize_and_remove_stopwords, analyze_sentiment, get_emotional_score
from database.connection import get_db_connection
from database.operations import create_database, create_movie_table, insert_data


class MovieCrawler:
    """
    电影评论爬虫类
    """
    def __init__(self):
        """
        初始化爬虫
        """
        self.stop_words = load_stop_words()
        self.current_movie_name = ""

    def get_movie_info(self, tab):
        """
        获取电影基本信息
        """
        try:
            movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
            movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
            logger.info(f'电影名称: {movie_name} ({movie_year})')
            self.current_movie_name = f"{movie_name} ({movie_year})"
            return movie_name, movie_year
        except Exception as e:
            logger.error(f"获取电影信息失败: {e}")
            return "未知电影", "未知年份"

    def get_movie_score(self, tab):
        """
        获取电影评分
        """
        try:
            movie_score = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/strong').text
            logger.info(f'豆瓣评分: {movie_score}')
            return movie_score
        except Exception as e:
            logger.error(f"获取豆瓣评分失败: {e}")
            return "N/A"

    def get_evaluators_count(self, tab):
        """
        获取评价人数
        """
        try:
            evaluators_count = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span').text
            logger.info(f'评价人数: {evaluators_count}')
            return evaluators_count
        except Exception as e:
            logger.error(f"获取评价人数失败: {e}")
            return "N/A"

    def get_movie_id(self, tab):
        """
        获取电影ID
        """
        try:
            url_short_review = tab.ele('x://*[@id="hot-comments"]/a').attr('href')
            parts = url_short_review.split('/')
            subject_index = parts.index('subject') if 'subject' in parts else -1

            if subject_index != -1 and len(parts) > subject_index + 1:
                movie_id = parts[subject_index + 1].split('?')[0].split('/')[0]
                logger.info(f"提取的电影ID: {movie_id}")
                return movie_id
            else:
                logger.error("未找到有效的电影ID")
                return None
        except Exception as e:
            logger.error(f"获取短评链接失败: {e}")
            return None

    def process_comment(self, tag_div, movie_name, movie_year, movie_score, evaluators_count):
        """
        处理单条评论
        """
        try:
            comment_content = tag_div.ele('@class=comment-content').text
            logger.debug(f"评论内容: {comment_content[:30]}...")

            try:
                user_rating = tag_div.ele('@class^=allstar', timeout=1).attr('title')
            except:
                user_rating = '未评'

            try:
                comment_time = tag_div.ele('@class=comment-time', timeout=1).text
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cleaned_comments = clean_text(comment_content)
            tokenized_comments = tokenize_and_remove_stopwords(cleaned_comments, self.stop_words)

            sentiment = analyze_sentiment(tokenized_comments)
            emotional_score = get_emotional_score(tokenized_comments)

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
        """
        保存数据到数据库
        """
        try:
            conn = get_db_connection(Config.CRAWLER_DB_CONFIG)
            if not conn:
                return

            create_db_query = f"CREATE DATABASE IF NOT EXISTS {Config.CRAWLER_DB_CONFIG['database']}"
            create_database(conn, create_db_query)

            conn = get_db_connection(Config.CRAWLER_DB_CONFIG)
            if not conn:
                return

            table_name = create_movie_table(conn, movie_name)
            data_to_insert = df.to_dict('records')
            insert_data(conn, table_name, data_to_insert)

            conn.close()
        except Exception as e:
            logger.error(f"保存到数据库失败: {e}")

    def run(self, movie_url, num_pages):
        """
        运行爬虫
        """
        logger.info(f"开始爬取: {movie_url} (页数: {num_pages})")

        try:
            tab = ChromiumPage()
            tab.get(movie_url)
            tab.wait(2)
            logger.info("页面加载完成")
        except Exception as e:
            logger.error(f"浏览器初始化失败: {e}")
            return

        movie_name, movie_year = self.get_movie_info(tab)
        movie_score = self.get_movie_score(tab)
        evaluators_count = self.get_evaluators_count(tab)
        movie_id = self.get_movie_id(tab)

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
                        comment_data = self.process_comment(tag_div, movie_name, movie_year, movie_score, evaluators_count)
                        if comment_data:
                            comments_list.append(comment_data)
                            all_comments += comment_data['comment_content'] + ' '
                except Exception as e:
                    logger.error(f"处理第 {i + 1} 页时出错: {e}")
                    continue

        try:
            tab.quit()
            logger.info("浏览器已关闭")
        except:
            pass

        if comments_list:
            df = pd.DataFrame(comments_list)
            df.to_csv(Config.CSV_FILE_PATH, index=False, encoding='utf-8-sig')
            logger.info(f'数据保存成功: {Config.CSV_FILE_PATH}')

            self.save_to_database(df, movie_name)
            return df, all_comments
        else:
            logger.warning("未抓取到任何评论数据")
            return None, None
