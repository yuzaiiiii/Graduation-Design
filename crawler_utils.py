"""
爬虫工具模块
提供爬虫增强功能：重试机制、随机延迟、User-Agent轮换等
"""
import time
import random
import logging
from typing import TypeVar, Callable, Any, Optional
from functools import wraps
from config import config

logger = logging.getLogger(__name__)

T = TypeVar('T')


class RetryPolicy:
    """重试策略类"""
    
    def __init__(
        self,
        max_retries: int = None,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
        jitter: bool = True
    ):
        self.max_retries = max_retries if max_retries is not None else config.RETRY_TIMES
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.jitter = jitter
    
    def calculate_delay(self, attempt: int) -> float:
        """计算下次重试的延迟时间"""
        delay = self.initial_delay * (self.backoff_factor ** attempt)
        
        if self.jitter:
            delay = delay * random.uniform(0.8, 1.2)
        
        return min(delay, self.max_delay)
    
    def should_retry(self, attempt: int, exception: Exception = None) -> bool:
        """判断是否应该重试"""
        return attempt < self.max_retries


def with_retry(
    retry_policy: Optional[RetryPolicy] = None,
    exceptions: tuple = (Exception,),
    logger_instance: Optional[logging.Logger] = None
) -> Callable:
    """
    重试装饰器
    
    Args:
        retry_policy: 重试策略
        exceptions: 需要捕获的异常类型
        logger_instance: 日志记录器
    
    Usage:
        @with_retry()
        def some_function():
            pass
    """
    if retry_policy is None:
        retry_policy = RetryPolicy()
    
    if logger_instance is None:
        logger_instance = logger
    
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            
            for attempt in range(retry_policy.max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if not retry_policy.should_retry(attempt, e):
                        logger_instance.error(
                            f"函数 {func.__name__} 执行失败，已达到最大重试次数 {retry_policy.max_retries}"
                        )
                        raise
                    
                    delay = retry_policy.calculate_delay(attempt)
                    logger_instance.warning(
                        f"函数 {func.__name__} 执行失败 (尝试 {attempt + 1}/{retry_policy.max_retries + 1})，"
                        f"错误: {e}，{delay:.2f} 秒后重试..."
                    )
                    time.sleep(delay)
            
            if last_exception is not None:
                raise last_exception
        
        return wrapper
    
    return decorator


class CrawlerDelay:
    """爬虫延迟控制类"""
    
    def __init__(
        self,
        min_delay: float = None,
        max_delay: float = None
    ):
        self.min_delay = min_delay if min_delay is not None else config.MIN_DELAY
        self.max_delay = max_delay if max_delay is not None else config.MAX_DELAY
        self._last_request_time = 0
    
    def random_delay(self) -> float:
        """生成随机延迟时间"""
        delay = random.uniform(self.min_delay, self.max_delay)
        return delay
    
    def wait(self, additional_delay: float = 0.0) -> float:
        """
        执行延迟等待
        
        Args:
            additional_delay: 额外的延迟时间
        
        Returns:
            实际等待的时间
        """
        delay = self.random_delay() + additional_delay
        
        current_time = time.time()
        elapsed = current_time - self._last_request_time
        
        if elapsed < delay:
            wait_time = delay - elapsed
            time.sleep(wait_time)
            actual_delay = wait_time
        else:
            actual_delay = 0
        
        self._last_request_time = time.time()
        return actual_delay
    
    def reset(self):
        """重置请求时间记录"""
        self._last_request_time = 0


class UserAgentRotator:
    """User-Agent轮换器"""
    
    def __init__(self, user_agents: list = None):
        if user_agents is None:
            user_agents = config.USER_AGENTS
        
        self.user_agents = user_agents
        self._index = 0
    
    def get_next(self) -> str:
        """获取下一个User-Agent（顺序轮换）"""
        if not self.user_agents:
            return ''
        
        ua = self.user_agents[self._index]
        self._index = (self._index + 1) % len(self.user_agents)
        return ua
    
    def get_random(self) -> str:
        """获取随机的User-Agent"""
        if not self.user_agents:
            return ''
        
        return random.choice(self.user_agents)
    
    def add_user_agent(self, user_agent: str):
        """添加新的User-Agent"""
        if user_agent and user_agent not in self.user_agents:
            self.user_agents.append(user_agent)


class DoubanElementLocator:
    """
    豆瓣页面元素定位器
    集中管理所有元素定位，便于维护和适配网站改版
    """
    
    MOVIE_TITLE_SELECTORS = [
        {'type': 'xpath', 'value': '//*[@id="content"]/h1/span[1]'},
        {'type': 'css', 'value': '#content > h1 > span[property="v:itemreviewed"]'},
    ]
    
    MOVIE_YEAR_SELECTORS = [
        {'type': 'xpath', 'value': '//*[@id="content"]/h1/span[2]'},
        {'type': 'css', 'value': '#content > h1 > span.year'},
    ]
    
    MOVIE_SCORE_SELECTORS = [
        {'type': 'xpath', 'value': '//*[@id="interest_sectl"]/div[1]/div[2]/strong'},
        {'type': 'css', 'value': 'strong[property="v:average"]'},
    ]
    
    EVALUATORS_COUNT_SELECTORS = [
        {'type': 'xpath', 'value': '//*[@id="interest_sectl"]/div[1]/div[2]/div/div[2]/a/span'},
        {'type': 'css', 'value': 'a[href="collections"] > span'},
    ]
    
    HOT_COMMENTS_LINK_SELECTORS = [
        {'type': 'xpath', 'value': '//*[@id="hot-comments"]/a'},
        {'type': 'css', 'value': '#hot-comments > a'},
    ]
    
    COMMENT_ITEMS_SELECTORS = [
        {'type': 'css', 'value': '.comment'},
        {'type': 'xpath', 'value': '//div[@class="comment"]'},
    ]
    
    COMMENT_CONTENT_SELECTORS = [
        {'type': 'css', 'value': '.comment-content'},
        {'type': 'xpath', 'value': './/span[@class="comment-content"]'},
    ]
    
    COMMENT_RATING_SELECTORS = [
        {'type': 'css', 'value': '[class^="allstar"]'},
        {'type': 'xpath', 'value': './/span[contains(@class, "allstar")]'},
    ]
    
    COMMENT_TIME_SELECTORS = [
        {'type': 'css', 'value': '.comment-time'},
        {'type': 'xpath', 'value': './/span[@class="comment-time"]'},
    ]
    
    @classmethod
    def find_element(cls, page, selectors: list):
        """
        使用多种选择器尝试查找元素
        
        Args:
            page: DrissionPage页面对象
            selectors: 选择器列表
        
        Returns:
            找到的元素，未找到返回None
        """
        for selector in selectors:
            try:
                if selector['type'] == 'xpath':
                    element = page.ele(f'x:{selector["value"]}', timeout=2)
                elif selector['type'] == 'css':
                    element = page.ele(selector['value'], timeout=2)
                else:
                    continue
                
                if element:
                    return element
            except Exception as e:
                logger.debug(f"选择器 {selector} 查找失败: {e}")
                continue
        
        return None
    
    @classmethod
    def find_elements(cls, page, selectors: list):
        """
        使用多种选择器尝试查找多个元素
        
        Args:
            page: DrissionPage页面对象
            selectors: 选择器列表
        
        Returns:
            找到的元素列表，未找到返回空列表
        """
        for selector in selectors:
            try:
                if selector['type'] == 'xpath':
                    elements = page.eles(f'x:{selector["value"]}', timeout=2)
                elif selector['type'] == 'css':
                    elements = page.eles(selector['value'], timeout=2)
                else:
                    continue
                
                if elements:
                    return elements
            except Exception as e:
                logger.debug(f"选择器 {selector} 查找失败: {e}")
                continue
        
        return []


crawler_delay = CrawlerDelay()
user_agent_rotator = UserAgentRotator()
