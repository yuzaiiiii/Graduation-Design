# 项目重构说明

## 一、拆分后的模块及核心职责

### 1. config 目录
- **settings.py**: 应用配置管理，包含数据库配置、Flask配置、文件路径配置等

### 2. database 目录
- **connection.py**: 数据库连接单例模式实现，确保全局唯一连接
- **operations.py**: 数据库操作封装，包含初始化、创建表、插入数据等

### 3. logger 目录
- **app_logger.py**: 日志系统配置，提供统一的日志记录

### 4. modules 目录
- **auth.py**: 用户认证模块，包含注册、登录、登出、权限验证
- **crawler.py**: 电影评论爬虫模块，封装爬取逻辑
- **text_analysis.py**: 文本处理和分析模块，包含分词、去停用词、情感分析
- **visualization.py**: 数据可视化模块，包含词云、图表生成

### 5. utils 目录
- **baidu_api.py**: 百度API工具，包含token获取和情感分析

### 6. 根目录文件
- **app.py**: Flask应用主入口
- **demo.py**: 演示脚本
- **requirements.txt**: 依赖清单

## 二、核心依赖清单

```
Flask
Werkzeug
pandas==1.5.3
jieba
snownlp
wordcloud
matplotlib
mysql-connector-python
DrissionPage
requests
numpy
```

## 三、重构过程中解决的核心问题

1. **全局变量问题**: 移除了原代码中的全局变量，改为通过配置文件传递
2. **代码复用问题**: 将重复逻辑抽取到独立模块，提高代码复用性
3. **异常处理不统一**: 统一了异常处理机制，使用日志记录错误
4. **职责不清晰**: 按功能拆分模块，每个模块职责单一
5. **代码风格问题**: 统一使用下划线命名法，所有函数添加中文注释
6. **数据库连接问题**: 实现单例模式，确保全局唯一数据库连接
7. **依赖管理问题**: 创建requirements.txt文件，固定pandas版本为1.5.x
8. **代码可读性问题**: 按分层架构组织代码，提高可读性和可维护性

## 四、架构说明

采用分层架构，分为：
- **配置层**: config/settings.py
- **基础设施层**: database/, logger/
- **业务逻辑层**: modules/
- **工具层**: utils/
- **应用入口层**: app.py
