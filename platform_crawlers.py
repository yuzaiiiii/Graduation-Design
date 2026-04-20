from abc import ABC, abstractmethod
from DrissionPage import ChromiumPage
import datetime
import re
import os
import pandas as pd
import logging
from snownlp import SnowNLP
from collections import Counter
import jieba


# 配置日志
logger = logging.getLogger(__name__)


class BasePlatformCrawler(ABC):
    """
    电影平台爬取器抽象基类
    定义了所有平台爬取器必须实现的接口
    """
    
    def __init__(self, stop_words, font_path, current_dir):
        """
        初始化爬取器
        
        参数:
            stop_words: 停用词集合
            font_path: 字体文件路径
            current_dir: 当前工作目录
        """
        self.stop_words = stop_words
        self.font_path = font_path
        self.current_dir = current_dir
        self.movie_name = "未知电影"
        self.movie_year = "未知年份"
        self.movie_score = "N/A"
        self.evaluators_count = "N/A"
        self.comments_list = []
        self.all_comments = ''
        self.tab = None
    
    @abstractmethod
    def get_platform_name(self):
        """
        返回平台名称
        例如: "豆瓣电影", "猫眼电影", "IMDb"
        """
        pass
    
    @abstractmethod
    def validate_url(self, url):
        """
        验证URL是否属于当前平台
        
        参数:
            url: 待验证的URL
            
        返回:
            bool: True 如果URL有效，否则 False
        """
        pass
    
    @abstractmethod
    def get_movie_info(self, tab):
        """
        从页面获取电影基本信息
        
        参数:
            tab: ChromiumPage的页面对象
        """
        pass
    
    @abstractmethod
    def get_comments(self, tab, num_pages, movie_url):
        """
        爬取评论数据
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
            movie_url: 电影URL
        """
        pass
    
    @abstractmethod
    def process_comment(self, comment_element):
        """
        处理单个评论元素
        
        参数:
            comment_element: 评论元素
            
        返回:
            dict: 处理后的评论数据
        """
        pass
    
    def clean_text(self, text):
        """清理文本数据"""
        try:
            text = re.sub(r'<[^>]+>', '', text)
            text = re.sub(r'[^\w\s]', '', text)
            text = re.sub(r'\s+', ' ', text).strip()
            text = text.lower()
            text = re.sub(r'\d+', '', text)
            return text
        except Exception as e:
            logger.error(f"文本清理错误: {e}")
            return text
    
    def tokenize_and_remove_stopwords(self, text):
        """分词并去除停用词"""
        try:
            words = jieba.lcut(text)
            filtered_words = [word for word in words if word not in self.stop_words and len(word) > 1]
            return ' '.join(filtered_words)
        except Exception as e:
            logger.error(f"分词错误: {e}")
            return text
    
    def analyze_sentiment(self, comment):
        """分析评论的情感"""
        try:
            s = SnowNLP(comment)
            sentiment_score = s.sentiments
            return '正面' if sentiment_score >= 0.5 else '负面'
        except Exception as e:
            logger.error(f"情感分析失败: {e}")
            return '中性'
    
    def get_emotional_score(self, comment):
        """获取情感评分"""
        try:
            s = SnowNLP(comment)
            return s.sentiments
        except:
            return 0.5
    
    def crawl(self, movie_url, num_pages):
        """
        执行完整的爬取流程
        
        参数:
            movie_url: 电影URL
            num_pages: 要爬取的页数
            
        返回:
            tuple: (comments_list, all_comments)
        """
        logger.info(f"开始在{self.get_platform_name()}爬取: {movie_url} (页数: {num_pages})")
        
        try:
            self.tab = ChromiumPage()
            self.tab.get(movie_url)
            self.tab.wait(2)
            logger.info("页面加载完成")
        except Exception as e:
            logger.error(f"浏览器初始化失败: {e}")
            return [], ''
        
        try:
            self.get_movie_info(self.tab)
            logger.info(f'电影名称: {self.movie_name} ({self.movie_year})')
        except Exception as e:
            logger.error(f"获取电影信息失败: {e}")
        
        try:
            self.get_comments(self.tab, num_pages, movie_url)
        except Exception as e:
            logger.error(f"爬取评论失败: {e}")
        
        try:
            self.tab.quit()
            logger.info("浏览器已关闭")
        except:
            pass
        
        return self.comments_list, self.all_comments
    
    def get_movie_full_name(self):
        """获取电影完整名称（含年份）"""
        return f"{self.movie_name} ({self.movie_year})"


class DoubanCrawler(BasePlatformCrawler):
    """
    豆瓣电影爬取器
    实现了BasePlatformCrawler接口，专门用于爬取豆瓣电影的评论数据
    """
    
    def get_platform_name(self):
        """返回平台名称"""
        return "豆瓣电影"
    
    def validate_url(self, url):
        """
        验证URL是否属于豆瓣电影
        
        参数:
            url: 待验证的URL
            
        返回:
            bool: True 如果URL有效，否则 False
        """
        douban_patterns = [
            r'^https?://movie\.douban\.com/subject/\d+/?',
            r'^https?://www\.douban\.com/subject/\d+/?'
        ]
        
        for pattern in douban_patterns:
            if re.match(pattern, url):
                return True
        return False
    
    def get_movie_info(self, tab):
        """
        从豆瓣页面获取电影基本信息
        
        参数:
            tab: ChromiumPage的页面对象
        """
        try:
            self.movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
        except Exception as e:
            logger.error(f"获取电影名称失败: {e}")
            self.movie_name = "未知电影"
        
        try:
            self.movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
        except Exception as e:
            logger.error(f"获取电影年份失败: {e}")
            self.movie_year = "未知年份"
        
        try:
            self.movie_score = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/strong').text
            logger.info(f'豆瓣评分: {self.movie_score}')
        except Exception as e:
            logger.error(f"获取豆瓣评分失败: {e}")
            self.movie_score = "N/A"
        
        try:
            self.evaluators_count = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span').text
            logger.info(f'评价人数: {self.evaluators_count}')
        except Exception as e:
            logger.error(f"获取评价人数失败: {e}")
            self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        """
        爬取豆瓣电影评论
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
            movie_url: 电影URL
        """
        movie_id = self._extract_movie_id(tab)
        if not movie_id:
            logger.error("无法提取电影ID，无法爬取评论")
            return
        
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
                    comment_data = self.process_comment(tag_div)
                    if comment_data:
                        self.comments_list.append(comment_data)
                        self.all_comments += comment_data['comment_content'] + ' '
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue
    
    def _extract_movie_id(self, tab):
        """
        从页面中提取豆瓣电影ID
        
        参数:
            tab: ChromiumPage的页面对象
            
        返回:
            str: 电影ID，如果失败则返回None
        """
        try:
            url_ShortReview = tab.ele('x://*[@id="hot-comments"]/a').attr('href')
            parts = url_ShortReview.split('/')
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
    
    def process_comment(self, comment_element):
        """
        处理豆瓣电影的单个评论元素
        
        参数:
            comment_element: 评论元素
            
        返回:
            dict: 处理后的评论数据
        """
        try:
            comment_content = comment_element.ele('@class=comment-content').text
            logger.debug(f"评论内容: {comment_content[:30]}...")
            
            try:
                user_rating = comment_element.ele('@class^=allstar', timeout=1).attr('title')
            except:
                user_rating = '未评'
            
            try:
                comment_time = comment_element.ele('@class=comment-time', timeout=1).text
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned_comments = self.clean_text(comment_content)
            tokenized_comments = self.tokenize_and_remove_stopwords(cleaned_comments)
            
            sentiment = self.analyze_sentiment(tokenized_comments)
            emotional_score = self.get_emotional_score(tokenized_comments)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}分",
                'number_of_evaluators': f"{self.evaluators_count}人已评价",
                'user_score': user_rating,
                'comment_content': tokenized_comments,
                'comment_time': comment_time,
                'sentiment': sentiment,
                'emotional_score': emotional_score,
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


class MaoyanCrawler(BasePlatformCrawler):
    """
    猫眼电影爬取器
    实现了BasePlatformCrawler接口，专门用于爬取猫眼电影的评论数据
    """
    
    def get_platform_name(self):
        """返回平台名称"""
        return "猫眼电影"
    
    def validate_url(self, url):
        """
        验证URL是否属于猫眼电影
        
        参数:
            url: 待验证的URL
            
        返回:
            bool: True 如果URL有效，否则 False
        """
        maoyan_patterns = [
            r'^https?://maoyan\.com/film/\d+/?',
            r'^https?://www\.maoyan\.com/film/\d+/?',
            r'^https?://piaofang\.maoyan\.com/movie/\d+/?'
        ]
        
        for pattern in maoyan_patterns:
            if re.match(pattern, url):
                return True
        return False
    
    def get_movie_info(self, tab):
        """
        从猫眼页面获取电影基本信息
        
        参数:
            tab: ChromiumPage的页面对象
        """
        try:
            self.movie_name = tab.ele('x://*[@class="movie-name"]').text
            if not self.movie_name:
                self.movie_name = tab.ele('x://h1').text
        except Exception as e:
            logger.error(f"获取电影名称失败: {e}")
            self.movie_name = "未知电影"
        
        try:
            movie_info = tab.ele('x://*[@class="movie-info"]').text
            year_match = re.search(r'(\d{4})', movie_info)
            if year_match:
                self.movie_year = year_match.group(1)
        except:
            try:
                page_text = tab.text
                year_match = re.search(r'(\d{4})年', page_text)
                if year_match:
                    self.movie_year = year_match.group(1)
                else:
                    self.movie_year = "未知年份"
            except:
                self.movie_year = "未知年份"
        
        try:
            self.movie_score = tab.ele('x://*[@class="score-num"]').text
            if not self.movie_score:
                score_ele = tab.ele('x://*[contains(@class, "score")]')
                if score_ele:
                    self.movie_score = score_ele.text
            logger.info(f'猫眼评分: {self.movie_score}')
        except Exception as e:
            logger.error(f"获取猫眼评分失败: {e}")
            self.movie_score = "N/A"
        
        try:
            evaluators_ele = tab.ele('x://*[contains(@class, "comment-num") or contains(@class, "person-num")]')
            if evaluators_ele:
                self.evaluators_count = evaluators_ele.text
            else:
                page_text = tab.text
                evaluators_match = re.search(r'(\d+)[人万].*评价', page_text)
                if evaluators_match:
                    self.evaluators_count = evaluators_match.group(1)
            logger.info(f'评价人数: {self.evaluators_count}')
        except Exception as e:
            logger.error(f"获取评价人数失败: {e}")
            self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        """
        爬取猫眼电影评论
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
            movie_url: 电影URL
        """
        movie_id = self._extract_movie_id(movie_url)
        if not movie_id:
            logger.error("无法提取电影ID，尝试从页面获取评论")
            self._get_comments_from_page(tab, num_pages)
            return
        
        comments_url = f'https://maoyan.com/film/{movie_id}/comments'
        logger.info(f"评论页面URL: {comments_url}")
        
        for i in range(num_pages):
            try:
                if i == 0:
                    tab.get(comments_url)
                else:
                    next_btn = tab.ele('x://*[contains(@class, "next") or contains(text(), "下一页")]')
                    if next_btn:
                        next_btn.click()
                    else:
                        logger.info("没有更多页面")
                        break
                
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "comment-item") or contains(@class, "comment-list")]/div')
                if not comments:
                    comments = tab.eles('@class=comment-item')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "comment")]')
                
                logger.info(f"找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    comment_data = self.process_comment(comment_div)
                    if comment_data:
                        self.comments_list.append(comment_data)
                        self.all_comments += comment_data['comment_content'] + ' '
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue
    
    def _get_comments_from_page(self, tab, num_pages):
        """
        直接从当前页面获取评论（当无法提取电影ID时使用）
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
        """
        for i in range(num_pages):
            try:
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "comment-item") or contains(@class, "comment-list")]/div')
                if not comments:
                    comments = tab.eles('@class=comment-item')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "comment")]')
                
                logger.info(f"找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    comment_data = self.process_comment(comment_div)
                    if comment_data:
                        self.comments_list.append(comment_data)
                        self.all_comments += comment_data['comment_content'] + ' '
                
                if i < num_pages - 1:
                    next_btn = tab.ele('x://*[contains(@class, "next") or contains(text(), "下一页")]')
                    if next_btn:
                        next_btn.click()
                        tab.wait(2)
                    else:
                        logger.info("没有更多页面")
                        break
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue
    
    def _extract_movie_id(self, url):
        """
        从URL中提取猫眼电影ID
        
        参数:
            url: 电影URL
            
        返回:
            str: 电影ID，如果失败则返回None
        """
        try:
            patterns = [
                r'film/(\d+)',
                r'movie/(\d+)'
            ]
            
            for pattern in patterns:
                match = re.search(pattern, url)
                if match:
                    movie_id = match.group(1)
                    logger.info(f"提取的电影ID: {movie_id}")
                    return movie_id
            
            return None
        except Exception as e:
            logger.error(f"提取电影ID失败: {e}")
            return None
    
    def process_comment(self, comment_element):
        """
        处理猫眼电影的单个评论元素
        
        参数:
            comment_element: 评论元素
            
        返回:
            dict: 处理后的评论数据
        """
        try:
            try:
                comment_content = comment_element.ele('x:.//*[contains(@class, "comment-content") or contains(@class, "content")]').text
            except:
                comment_content = comment_element.text
            
            if not comment_content or len(comment_content.strip()) < 2:
                return None
            
            logger.debug(f"评论内容: {comment_content[:30]}...")
            
            try:
                rating_ele = comment_element.ele('x:.//*[contains(@class, "star") or contains(@class, "rating")]')
                if rating_ele:
                    user_rating = rating_ele.attr('title') if rating_ele.attr('title') else rating_ele.text
                else:
                    user_rating = '未评'
            except:
                user_rating = '未评'
            
            try:
                time_ele = comment_element.ele('x:.//*[contains(@class, "time") or contains(@class, "date")]')
                if time_ele:
                    comment_time = time_ele.text
                else:
                    comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned_comments = self.clean_text(comment_content)
            tokenized_comments = self.tokenize_and_remove_stopwords(cleaned_comments)
            
            sentiment = self.analyze_sentiment(tokenized_comments)
            emotional_score = self.get_emotional_score(tokenized_comments)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}分" if self.movie_score != "N/A" else "N/A",
                'number_of_evaluators': f"{self.evaluators_count}人已评价" if self.evaluators_count != "N/A" else "N/A",
                'user_score': user_rating,
                'comment_content': tokenized_comments,
                'comment_time': comment_time,
                'sentiment': sentiment,
                'emotional_score': emotional_score,
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


class ImdbCrawler(BasePlatformCrawler):
    """
    IMDb电影爬取器
    实现了BasePlatformCrawler接口，专门用于爬取IMDb电影的评论数据
    """
    
    def get_platform_name(self):
        """返回平台名称"""
        return "IMDb"
    
    def validate_url(self, url):
        """
        验证URL是否属于IMDb
        
        参数:
            url: 待验证的URL
            
        返回:
            bool: True 如果URL有效，否则 False
        """
        imdb_patterns = [
            r'^https?://www\.imdb\.com/title/tt\d+/?',
            r'^https?://imdb\.com/title/tt\d+/?',
            r'^https?://m\.imdb\.com/title/tt\d+/?'
        ]
        
        for pattern in imdb_patterns:
            if re.match(pattern, url):
                return True
        return False
    
    def get_movie_info(self, tab):
        """
        从IMDb页面获取电影基本信息
        
        参数:
            tab: ChromiumPage的页面对象
        """
        try:
            self.movie_name = tab.ele('x://h1').text
            if not self.movie_name:
                title_ele = tab.ele('x://*[contains(@class, "title")]')
                if title_ele:
                    self.movie_name = title_ele.text
        except Exception as e:
            logger.error(f"获取电影名称失败: {e}")
            self.movie_name = "未知电影"
        
        try:
            page_text = tab.text
            year_match = re.search(r'\((\d{4})\)', page_text)
            if year_match:
                self.movie_year = year_match.group(1)
            else:
                year_eles = tab.eles('x://span[contains(@class, "year") or contains(text(), "–")]')
                for ele in year_eles:
                    year_text = ele.text
                    year_match = re.search(r'(\d{4})', year_text)
                    if year_match:
                        self.movie_year = year_match.group(1)
                        break
        except Exception as e:
            logger.error(f"获取电影年份失败: {e}")
            self.movie_year = "未知年份"
        
        try:
            rating_ele = tab.ele('x://*[contains(@class, "ratingValue") or contains(@class, "imdbRating")]')
            if rating_ele:
                self.movie_score = rating_ele.text
            else:
                rating_match = re.search(r'(\d\.\d)\/10', tab.text)
                if rating_match:
                    self.movie_score = rating_match.group(1)
            logger.info(f'IMDb评分: {self.movie_score}')
        except Exception as e:
            logger.error(f"获取IMDb评分失败: {e}")
            self.movie_score = "N/A"
        
        try:
            votes_ele = tab.ele('x://*[contains(@class, "small") and contains(text(), "votes")]')
            if votes_ele:
                self.evaluators_count = votes_ele.text
            else:
                votes_match = re.search(r'([\d,]+)\s*votes', tab.text, re.IGNORECASE)
                if votes_match:
                    self.evaluators_count = votes_match.group(1)
            logger.info(f'评价人数: {self.evaluators_count}')
        except Exception as e:
            logger.error(f"获取评价人数失败: {e}")
            self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        """
        爬取IMDb电影评论
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
            movie_url: 电影URL
        """
        movie_id = self._extract_movie_id(movie_url)
        if not movie_id:
            logger.error("无法提取电影ID，尝试从页面获取评论")
            self._get_comments_from_page(tab, num_pages)
            return
        
        reviews_url = f'https://www.imdb.com/title/{movie_id}/reviews'
        logger.info(f"评论页面URL: {reviews_url}")
        
        try:
            tab.get(reviews_url)
            tab.wait(3)
        except Exception as e:
            logger.error(f"访问评论页面失败: {e}")
            return
        
        for i in range(num_pages):
            try:
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "review-container") or contains(@class, "lister-item")]')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "review")]')
                
                logger.info(f"找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    comment_data = self.process_comment(comment_div)
                    if comment_data:
                        self.comments_list.append(comment_data)
                        self.all_comments += comment_data['comment_content'] + ' '
                
                if i < num_pages - 1:
                    load_more_btn = tab.ele('x://*[contains(@class, "load-more") or contains(text(), "Load More") or contains(text(), "load more")]')
                    if load_more_btn:
                        load_more_btn.click()
                        tab.wait(3)
                    else:
                        logger.info("没有更多页面")
                        break
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue
    
    def _get_comments_from_page(self, tab, num_pages):
        """
        直接从当前页面获取评论（当无法提取电影ID时使用）
        
        参数:
            tab: ChromiumPage的页面对象
            num_pages: 要爬取的页数
        """
        for i in range(num_pages):
            try:
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "review-container") or contains(@class, "lister-item")]')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "review")]')
                
                logger.info(f"找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    comment_data = self.process_comment(comment_div)
                    if comment_data:
                        self.comments_list.append(comment_data)
                        self.all_comments += comment_data['comment_content'] + ' '
                
                if i < num_pages - 1:
                    load_more_btn = tab.ele('x://*[contains(@class, "load-more") or contains(text(), "Load More") or contains(text(), "load more")]')
                    if load_more_btn:
                        load_more_btn.click()
                        tab.wait(3)
                    else:
                        logger.info("没有更多页面")
                        break
            except Exception as e:
                logger.error(f"处理第 {i + 1} 页时出错: {e}")
                continue
    
    def _extract_movie_id(self, url):
        """
        从URL中提取IMDb电影ID
        
        参数:
            url: 电影URL
            
        返回:
            str: 电影ID，如果失败则返回None
        """
        try:
            pattern = r'title/(tt\d+)'
            match = re.search(pattern, url)
            if match:
                movie_id = match.group(1)
                logger.info(f"提取的电影ID: {movie_id}")
                return movie_id
            return None
        except Exception as e:
            logger.error(f"提取电影ID失败: {e}")
            return None
    
    def process_comment(self, comment_element):
        """
        处理IMDb的单个评论元素
        
        参数:
            comment_element: 评论元素
            
        返回:
            dict: 处理后的评论数据
        """
        try:
            try:
                title_ele = comment_element.ele('x:.//*[contains(@class, "title") or contains(@class, "review-title")]')
                content_ele = comment_element.ele('x:.//*[contains(@class, "text") or contains(@class, "content") or contains(@class, "review-text")]')
                
                title_text = title_ele.text if title_ele else ""
                content_text = content_ele.text if content_ele else ""
                
                comment_content = f"{title_text} {content_text}".strip()
            except:
                comment_content = comment_element.text
            
            if not comment_content or len(comment_content.strip()) < 2:
                return None
            
            logger.debug(f"评论内容: {comment_content[:30]}...")
            
            try:
                rating_ele = comment_element.ele('x:.//*[contains(@class, "rating") or contains(@class, "ipl-rating-star__rating")]')
                if rating_ele:
                    user_rating = rating_ele.text
                    if '/' not in user_rating:
                        user_rating = f"{user_rating}/10"
                else:
                    rating_match = re.search(r'(\d+)/10', comment_content)
                    if rating_match:
                        user_rating = f"{rating_match.group(1)}/10"
                    else:
                        user_rating = '未评'
            except:
                user_rating = '未评'
            
            try:
                time_ele = comment_element.ele('x:.//*[contains(@class, "date") or contains(@class, "review-date")]')
                if time_ele:
                    comment_time = time_ele.text
                else:
                    comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned_comments = self.clean_text(comment_content)
            tokenized_comments = self.tokenize_and_remove_stopwords(cleaned_comments)
            
            sentiment = self.analyze_sentiment(tokenized_comments)
            emotional_score = self.get_emotional_score(tokenized_comments)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}/10" if self.movie_score != "N/A" else "N/A",
                'number_of_evaluators': f"{self.evaluators_count}人已评价" if self.evaluators_count != "N/A" else "N/A",
                'user_score': user_rating,
                'comment_content': tokenized_comments,
                'comment_time': comment_time,
                'sentiment': sentiment,
                'emotional_score': emotional_score,
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


class PlatformFactory:
    """
    平台工厂类
    负责根据URL自动识别并创建对应的平台爬取器实例
    """
    
    _crawlers = [
        DoubanCrawler,
        MaoyanCrawler,
        ImdbCrawler
    ]
    
    @classmethod
    def get_all_platforms(cls):
        """
        获取所有支持的平台列表
        
        返回:
            list: 包含所有平台名称的列表
        """
        return [crawler(None, None, None).get_platform_name() for crawler in cls._crawlers]
    
    @classmethod
    def get_platform_by_url(cls, url):
        """
        根据URL识别平台
        
        参数:
            url: 电影URL
            
        返回:
            class: 对应的爬取器类，如果无法识别则返回None
        """
        for crawler_class in cls._crawlers:
            temp_crawler = crawler_class(None, None, None)
            if temp_crawler.validate_url(url):
                return crawler_class
        return None
    
    @classmethod
    def get_platform_by_name(cls, platform_name):
        """
        根据平台名称获取爬取器类
        
        参数:
            platform_name: 平台名称（如"豆瓣电影"、"猫眼电影"、"IMDb"）
            
        返回:
            class: 对应的爬取器类，如果无法识别则返回None
        """
        for crawler_class in cls._crawlers:
            temp_crawler = crawler_class(None, None, None)
            if temp_crawler.get_platform_name() == platform_name:
                return crawler_class
        return None
    
    @classmethod
    def create_crawler(cls, url, stop_words, font_path, current_dir, platform_name=None):
        """
        创建爬取器实例
        
        参数:
            url: 电影URL
            stop_words: 停用词集合
            font_path: 字体文件路径
            current_dir: 当前工作目录
            platform_name: 可选，指定平台名称（如果不指定则自动识别）
            
        返回:
            BasePlatformCrawler: 爬取器实例，如果无法识别平台则返回None
        """
        if platform_name:
            crawler_class = cls.get_platform_by_name(platform_name)
        else:
            crawler_class = cls.get_platform_by_url(url)
        
        if crawler_class:
            return crawler_class(stop_words, font_path, current_dir)
        else:
            logger.error(f"无法识别平台: {url}")
            return None
    
    @classmethod
    def register_crawler(cls, crawler_class):
        """
        注册新的平台爬取器
        
        参数:
            crawler_class: 爬取器类（必须继承自BasePlatformCrawler）
        """
        if issubclass(crawler_class, BasePlatformCrawler):
            cls._crawlers.append(crawler_class)
            logger.info(f"已注册新平台: {crawler_class(None, None, None).get_platform_name()}")
        else:
            logger.error("爬取器类必须继承自BasePlatformCrawler")
