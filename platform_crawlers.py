from abc import ABC, abstractmethod
from DrissionPage import ChromiumPage
import datetime
import re
import logging
from snownlp import SnowNLP
import jieba


logger = logging.getLogger(__name__)


PLATFORM_CONFIG = {
    'douban': {
        'name': '豆瓣电影',
        'patterns': [
            r'^https?://movie\.douban\.com/subject/\d+/?',
            r'^https?://www\.douban\.com/subject/\d+/?'
        ]
    },
    'maoyan': {
        'name': '猫眼电影',
        'patterns': [
            r'^https?://maoyan\.com/film/\d+/?',
            r'^https?://www\.maoyan\.com/film/\d+/?',
            r'^https?://piaofang\.maoyan\.com/movie/\d+/?'
        ]
    },
    'imdb': {
        'name': 'IMDb',
        'patterns': [
            r'^https?://www\.imdb\.com/title/tt\d+/?',
            r'^https?://imdb\.com/title/tt\d+/?',
            r'^https?://m\.imdb\.com/title/tt\d+/?'
        ]
    }
}


class BasePlatformCrawler(ABC):
    """
    电影平台爬取器抽象基类
    
    子类需要实现：
    - get_platform_config(): 返回平台配置字典
    - get_movie_info(tab): 获取电影信息
    - get_comments(tab, num_pages, movie_url): 爬取评论
    - process_comment(comment_element): 处理单条评论
    """
    
    def __init__(self, stop_words, font_path, current_dir):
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
    def get_platform_config(self):
        """返回平台配置字典，包含 'name' 和 'patterns'"""
        pass
    
    @abstractmethod
    def get_movie_info(self, tab):
        """从页面获取电影基本信息"""
        pass
    
    @abstractmethod
    def get_comments(self, tab, num_pages, movie_url):
        """爬取评论数据"""
        pass
    
    @abstractmethod
    def process_comment(self, comment_element):
        """处理单个评论元素，返回字典"""
        pass
    
    def get_platform_name(self):
        """返回平台名称"""
        config = self.get_platform_config()
        return config.get('name', '未知平台')
    
    @classmethod
    def validate_url(cls, url):
        """验证URL是否匹配当前平台"""
        if not url or not isinstance(url, str):
            return False
        
        url = url.strip()
        if not url:
            return False
        
        if hasattr(cls, 'get_platform_config'):
            config = cls.get_platform_config()  # 类方法不需要传入 cls
        else:
            config = {'patterns': []}
        
        for pattern in config.get('patterns', []):
            if re.match(pattern, url):
                return True
        return False
    
    def clean_text(self, text):
        """清理文本"""
        if not text:
            return ''
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        text = text.lower()
        text = re.sub(r'\d+', '', text)
        return text
    
    def tokenize_and_remove_stopwords(self, text):
        """分词并去除停用词"""
        if not text:
            return ''
        words = jieba.lcut(text)
        filtered_words = [word for word in words if word not in self.stop_words and len(word) > 1]
        return ' '.join(filtered_words)
    
    def analyze_sentiment(self, comment):
        """分析情感倾向"""
        try:
            s = SnowNLP(comment)
            return '正面' if s.sentiments >= 0.5 else '负面'
        except:
            return '中性'
    
    def get_emotional_score(self, comment):
        """获取情感评分"""
        try:
            return SnowNLP(comment).sentiments
        except:
            return 0.5
    
    def crawl(self, movie_url, num_pages):
        """执行完整爬取流程"""
        logger.info(f"开始爬取 {self.get_platform_name()}: {movie_url}")
        
        try:
            self.tab = ChromiumPage()
            self.tab.get(movie_url)
            self.tab.wait(2)
        except Exception as e:
            logger.error(f"浏览器初始化失败: {e}")
            return [], ''
        
        try:
            self.get_movie_info(self.tab)
            logger.info(f'电影: {self.movie_name} ({self.movie_year})')
        except Exception as e:
            logger.error(f"获取电影信息失败: {e}")
        
        try:
            self.get_comments(self.tab, num_pages, movie_url)
        except Exception as e:
            logger.error(f"爬取评论失败: {e}")
        
        try:
            self.tab.quit()
        except:
            pass
        
        return self.comments_list, self.all_comments
    
    def get_movie_full_name(self):
        """获取电影完整名称"""
        return f"{self.movie_name} ({self.movie_year})"


class DoubanCrawler(BasePlatformCrawler):
    """豆瓣电影爬取器"""
    
    @classmethod
    def get_platform_config(cls):
        return PLATFORM_CONFIG['douban']
    
    def get_movie_info(self, tab):
        try:
            self.movie_name = tab.ele('x://*[@id="content"]/h1/span[1]').text
        except:
            self.movie_name = "未知电影"
        
        try:
            self.movie_year = tab.ele('x://*[@id="content"]/h1/span[2]').text
        except:
            self.movie_year = "未知年份"
        
        try:
            self.movie_score = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/strong').text
        except:
            self.movie_score = "N/A"
        
        try:
            self.evaluators_count = tab.ele('x://*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span').text
        except:
            self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        movie_id = self._extract_movie_id(tab)
        if not movie_id:
            return
        
        for i in range(num_pages):
            try:
                start = i * 20
                page_url = f'https://movie.douban.com/subject/{movie_id}/comments?start={start}&limit=20&status=P&sort=new_score'
                tab.get(page_url)
                tab.wait(2)
                
                comments = tab.eles('@class=comment')
                logger.info(f"第{i+1}页找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    data = self.process_comment(comment_div)
                    if data:
                        self.comments_list.append(data)
                        self.all_comments += data['comment_content'] + ' '
            except Exception as e:
                logger.error(f"处理第{i+1}页出错: {e}")
    
    def _extract_movie_id(self, tab):
        try:
            url_short_review = tab.ele('x://*[@id="hot-comments"]/a').attr('href')
            parts = url_short_review.split('/')
            if 'subject' in parts:
                idx = parts.index('subject')
                if len(parts) > idx + 1:
                    return parts[idx + 1].split('?')[0].split('/')[0]
        except:
            pass
        return None
    
    def process_comment(self, comment_element):
        try:
            comment_content = comment_element.ele('@class=comment-content').text
            
            try:
                user_rating = comment_element.ele('@class^=allstar', timeout=1).attr('title')
            except:
                user_rating = '未评'
            
            try:
                comment_time = comment_element.ele('@class=comment-time', timeout=1).text
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned = self.clean_text(comment_content)
            tokenized = self.tokenize_and_remove_stopwords(cleaned)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}分",
                'number_of_evaluators': f"{self.evaluators_count}人已评价",
                'user_score': user_rating,
                'comment_content': tokenized,
                'comment_time': comment_time,
                'sentiment': self.analyze_sentiment(tokenized),
                'emotional_score': self.get_emotional_score(tokenized),
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


class MaoyanCrawler(BasePlatformCrawler):
    """猫眼电影爬取器"""
    
    @classmethod
    def get_platform_config(cls):
        return PLATFORM_CONFIG['maoyan']
    
    def get_movie_info(self, tab):
        try:
            self.movie_name = tab.ele('x://*[@class="movie-name"]').text
            if not self.movie_name:
                self.movie_name = tab.ele('x://h1').text
        except:
            self.movie_name = "未知电影"
        
        try:
            movie_info = tab.ele('x://*[@class="movie-info"]').text
            year_match = re.search(r'(\d{4})', movie_info)
            if year_match:
                self.movie_year = year_match.group(1)
        except:
            self.movie_year = "未知年份"
        
        try:
            self.movie_score = tab.ele('x://*[@class="score-num"]').text
        except:
            try:
                score_ele = tab.ele('x://*[contains(@class, "score")]')
                if score_ele:
                    self.movie_score = score_ele.text
            except:
                self.movie_score = "N/A"
        
        try:
            evaluators_ele = tab.ele('x://*[contains(@class, "comment-num") or contains(@class, "person-num")]')
            if evaluators_ele:
                self.evaluators_count = evaluators_ele.text
        except:
            self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        movie_id = self._extract_movie_id(movie_url)
        if movie_id:
            comments_url = f'https://maoyan.com/film/{movie_id}/comments'
            try:
                tab.get(comments_url)
                tab.wait(2)
            except:
                pass
        
        for i in range(num_pages):
            try:
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "comment-item")]')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "comment")]')
                
                logger.info(f"第{i+1}页找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    data = self.process_comment(comment_div)
                    if data:
                        self.comments_list.append(data)
                        self.all_comments += data['comment_content'] + ' '
                
                if i < num_pages - 1:
                    next_btn = tab.ele('x://*[contains(@class, "next") or contains(text(), "下一页")]')
                    if next_btn:
                        next_btn.click()
                        tab.wait(2)
                    else:
                        break
            except Exception as e:
                logger.error(f"处理第{i+1}页出错: {e}")
    
    def _extract_movie_id(self, url):
        try:
            match = re.search(r'film/(\d+)', url)
            if match:
                return match.group(1)
            match = re.search(r'movie/(\d+)', url)
            if match:
                return match.group(1)
        except:
            pass
        return None
    
    def process_comment(self, comment_element):
        try:
            try:
                comment_content = comment_element.ele('x:.//*[contains(@class, "comment-content") or contains(@class, "content")]').text
            except:
                comment_content = comment_element.text
            
            if not comment_content or len(comment_content.strip()) < 2:
                return None
            
            try:
                rating_ele = comment_element.ele('x:.//*[contains(@class, "star") or contains(@class, "rating")]')
                user_rating = rating_ele.attr('title') if rating_ele else '未评'
            except:
                user_rating = '未评'
            
            try:
                time_ele = comment_element.ele('x:.//*[contains(@class, "time") or contains(@class, "date")]')
                comment_time = time_ele.text if time_ele else datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned = self.clean_text(comment_content)
            tokenized = self.tokenize_and_remove_stopwords(cleaned)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}分" if self.movie_score != "N/A" else "N/A",
                'number_of_evaluators': f"{self.evaluators_count}人已评价" if self.evaluators_count != "N/A" else "N/A",
                'user_score': user_rating,
                'comment_content': tokenized,
                'comment_time': comment_time,
                'sentiment': self.analyze_sentiment(tokenized),
                'emotional_score': self.get_emotional_score(tokenized),
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


class ImdbCrawler(BasePlatformCrawler):
    """IMDb爬取器"""
    
    @classmethod
    def get_platform_config(cls):
        return PLATFORM_CONFIG['imdb']
    
    def get_movie_info(self, tab):
        try:
            self.movie_name = tab.ele('x://h1').text
        except:
            self.movie_name = "未知电影"
        
        try:
            page_text = tab.text
            year_match = re.search(r'\((\d{4})\)', page_text)
            if year_match:
                self.movie_year = year_match.group(1)
        except:
            self.movie_year = "未知年份"
        
        try:
            rating_ele = tab.ele('x://*[contains(@class, "ratingValue") or contains(@class, "imdbRating")]')
            if rating_ele:
                self.movie_score = rating_ele.text
        except:
            try:
                rating_match = re.search(r'(\d\.\d)\/10', tab.text)
                if rating_match:
                    self.movie_score = rating_match.group(1)
            except:
                self.movie_score = "N/A"
        
        try:
            votes_ele = tab.ele('x://*[contains(@class, "small") and contains(text(), "votes")]')
            if votes_ele:
                self.evaluators_count = votes_ele.text
        except:
            try:
                votes_match = re.search(r'([\d,]+)\s*votes', tab.text, re.IGNORECASE)
                if votes_match:
                    self.evaluators_count = votes_match.group(1)
            except:
                self.evaluators_count = "N/A"
    
    def get_comments(self, tab, num_pages, movie_url):
        movie_id = self._extract_movie_id(movie_url)
        if movie_id:
            reviews_url = f'https://www.imdb.com/title/{movie_id}/reviews'
            try:
                tab.get(reviews_url)
                tab.wait(3)
            except:
                pass
        
        for i in range(num_pages):
            try:
                tab.wait(2)
                
                comments = tab.eles('x://*[contains(@class, "review-container") or contains(@class, "lister-item")]')
                if not comments:
                    comments = tab.eles('x://div[contains(@class, "review")]')
                
                logger.info(f"第{i+1}页找到 {len(comments)} 条评论")
                
                for comment_div in comments:
                    data = self.process_comment(comment_div)
                    if data:
                        self.comments_list.append(data)
                        self.all_comments += data['comment_content'] + ' '
                
                if i < num_pages - 1:
                    load_more_btn = tab.ele('x://*[contains(@class, "load-more") or contains(text(), "Load More")]')
                    if load_more_btn:
                        load_more_btn.click()
                        tab.wait(3)
                    else:
                        break
            except Exception as e:
                logger.error(f"处理第{i+1}页出错: {e}")
    
    def _extract_movie_id(self, url):
        try:
            match = re.search(r'title/(tt\d+)', url)
            if match:
                return match.group(1)
        except:
            pass
        return None
    
    def process_comment(self, comment_element):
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
            
            try:
                rating_ele = comment_element.ele('x:.//*[contains(@class, "rating") or contains(@class, "ipl-rating-star__rating")]')
                if rating_ele:
                    user_rating = rating_ele.text
                    if '/' not in user_rating:
                        user_rating = f"{user_rating}/10"
                else:
                    rating_match = re.search(r'(\d+)/10', comment_content)
                    user_rating = f"{rating_match.group(1)}/10" if rating_match else '未评'
            except:
                user_rating = '未评'
            
            try:
                time_ele = comment_element.ele('x:.//*[contains(@class, "date") or contains(@class, "review-date")]')
                comment_time = time_ele.text if time_ele else datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            except:
                comment_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cleaned = self.clean_text(comment_content)
            tokenized = self.tokenize_and_remove_stopwords(cleaned)
            
            return {
                'movie_name': self.movie_name,
                'release_year': self.movie_year,
                'total_score': f"{self.movie_score}/10" if self.movie_score != "N/A" else "N/A",
                'number_of_evaluators': f"{self.evaluators_count}人已评价" if self.evaluators_count != "N/A" else "N/A",
                'user_score': user_rating,
                'comment_content': tokenized,
                'comment_time': comment_time,
                'sentiment': self.analyze_sentiment(tokenized),
                'emotional_score': self.get_emotional_score(tokenized),
                'platform': self.get_platform_name()
            }
        except Exception as e:
            logger.error(f"处理评论失败: {e}")
            return None


CRAWLER_CLASSES = {
    'douban': DoubanCrawler,
    'maoyan': MaoyanCrawler,
    'imdb': ImdbCrawler
}


def get_all_platforms():
    """获取所有支持的平台名称列表"""
    return [config['name'] for config in PLATFORM_CONFIG.values()]


def get_platform_by_url(url):
    """根据URL识别平台，返回爬取器类"""
    if not url or not isinstance(url, str):
        return None
    
    url = url.strip()
    
    for key, config in PLATFORM_CONFIG.items():
        for pattern in config['patterns']:
            if re.match(pattern, url):
                return CRAWLER_CLASSES.get(key)
    
    return None


def get_platform_by_name(platform_name):
    """根据平台名称获取爬取器类"""
    if not platform_name or not isinstance(platform_name, str):
        return None
    
    platform_name = platform_name.strip()
    
    for key, config in PLATFORM_CONFIG.items():
        if config['name'] == platform_name:
            return CRAWLER_CLASSES.get(key)
    
    return None


def create_crawler(url, stop_words, font_path, current_dir, platform_name=None):
    """
    创建爬取器实例
    
    参数:
        url: 电影URL
        stop_words: 停用词集合
        font_path: 字体路径
        current_dir: 当前目录
        platform_name: 可选，指定平台名称
    
    返回:
        爬取器实例，失败返回None
    """
    if platform_name:
        crawler_class = get_platform_by_name(platform_name)
    else:
        crawler_class = get_platform_by_url(url)
    
    if not crawler_class:
        logger.error(f"无法识别平台: {url}")
        return None
    
    try:
        return crawler_class(stop_words, font_path, current_dir)
    except Exception as e:
        logger.error(f"创建爬取器失败: {e}")
        return None


def is_platform_supported(platform_name):
    """检查平台是否被支持"""
    if not platform_name or not isinstance(platform_name, str):
        return False
    
    platform_name = platform_name.strip()
    
    for config in PLATFORM_CONFIG.values():
        if config['name'] == platform_name:
            return True
    
    return False


def register_platform(key, name, patterns, crawler_class):
    """
    注册新平台（简单实现）
    
    注意：这个函数只在内存中注册，不会持久化。
    如果需要永久添加新平台，请直接修改 PLATFORM_CONFIG 和 CRAWLER_CLASSES 字典。
    """
    if not key or not name or not patterns or not crawler_class:
        logger.error("注册平台失败：参数不完整")
        return False
    
    PLATFORM_CONFIG[key] = {
        'name': name,
        'patterns': patterns
    }
    CRAWLER_CLASSES[key] = crawler_class
    
    logger.info(f"已注册新平台: {name}")
    return True


class PlatformFactory:
    """
    平台工厂类（保持向后兼容）
    
    这个类的存在是为了保持与原有代码的兼容性。
    新代码建议直接使用模块级别的函数：
    - get_all_platforms()
    - get_platform_by_url()
    - get_platform_by_name()
    - create_crawler()
    """
    
    @classmethod
    def get_all_platforms(cls):
        return get_all_platforms()
    
    @classmethod
    def get_platform_by_url(cls, url):
        return get_platform_by_url(url)
    
    @classmethod
    def get_platform_by_name(cls, platform_name):
        return get_platform_by_name(platform_name)
    
    @classmethod
    def create_crawler(cls, url, stop_words, font_path, current_dir, platform_name=None):
        return create_crawler(url, stop_words, font_path, current_dir, platform_name)
    
    @classmethod
    def register_crawler(cls, crawler_class):
        """
        注册新爬取器（保持向后兼容）
        
        注意：这个方法是简化实现，不支持自动检测配置。
        建议使用 register_platform() 函数或直接修改配置字典。
        """
        try:
            if hasattr(crawler_class, 'get_platform_config'):
                config = crawler_class.get_platform_config()
                name = config.get('name', '')
                patterns = config.get('patterns', [])
                
                if name and patterns:
                    key = name.lower().replace(' ', '_')
                    return register_platform(key, name, patterns, crawler_class)
            
            logger.error("无法自动获取爬取器配置，注册失败")
            return False
        except Exception as e:
            logger.error(f"注册爬取器失败: {e}")
            return False
