#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试优化的精评筛选功能"""

import os
import sys
import pandas as pd
import jieba
from collections import Counter
import time

# 添加当前目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# 从app.py导入函数
from app import (
    load_stop_words,
    extract_keywords_from_comments,
    calculate_comment_relevance,
    calculate_comment_quality,
    calculate_sentiment_strength,
    calculate_global_word_frequency,
    get_high_frequency_words,
    group_comments_by_feature_words,
    calculate_group_importance,
    select_elite_comments
)

def test_optimized_elite_comments():
    """测试优化的精评筛选功能"""
    print("=" * 70)
    print("测试优化的精评筛选功能（O(n)时间复杂度）")
    print("=" * 70)
    
    # 读取CSV文件
    csv_path = os.path.join(current_dir, '豆瓣短评.csv')
    if not os.path.exists(csv_path):
        print(f"错误: 找不到CSV文件: {csv_path}")
        return
    
    print(f"\n【步骤1】读取评论数据...")
    df = pd.read_csv(csv_path)
    print(f"   OK 共 {len(df)} 条评论")
    
    # 提取所有评论内容和关键词
    print(f"\n【步骤2】提取电影关键词...")
    all_comments = ' '.join(df['comment_content'].dropna().tolist())
    movie_keywords = extract_keywords_from_comments(all_comments)
    
    print(f"   OK 共提取 {len(movie_keywords)} 个电影关键词")
    print(f"   电影关键词TOP10:")
    for i, (word, weight) in enumerate(sorted(movie_keywords.items(), key=lambda x: x[1], reverse=True)[:10]):
        print(f"      {i+1}. {word} (权重: {weight:.2f})")
    
    # 统计全局词汇频率
    print(f"\n【步骤3】统计全局词汇频率...")
    start_time = time.time()
    global_word_counts = calculate_global_word_frequency(df)
    freq_time = time.time() - start_time
    
    print(f"   OK 共统计 {len(global_word_counts)} 个不同词汇")
    print(f"   耗时: {freq_time:.4f}秒")
    
    # 提取高频词汇
    print(f"\n【步骤4】提取高频词汇（重复量最高的词汇）...")
    high_freq_words = get_high_frequency_words(global_word_counts, top_n=50, min_freq=2)
    
    print(f"   OK 共提取 {len(high_freq_words)} 个高频词汇")
    print(f"   高频词汇TOP15（重复量最高）:")
    for i, (word, weight) in enumerate(sorted(high_freq_words.items(), key=lambda x: x[1], reverse=True)[:15]):
        original_count = int(weight * list(global_word_counts.values())[0] if global_word_counts else 0)
        print(f"      {i+1}. {word} (出现约 {original_count if original_count > 0 else '多次'} 次)")
    
    # 基于特征词汇分组评论
    print(f"\n【步骤5】基于特征词汇分组评论（O(n)算法）...")
    start_time = time.time()
    comment_groups = group_comments_by_feature_words(
        df, high_freq_words, movie_keywords, top_k_features=10
    )
    group_time = time.time() - start_time
    
    print(f"   OK 共分为 {len(comment_groups)} 个话题组")
    print(f"   耗时: {group_time:.4f}秒")
    
    # 计算组重要性
    print(f"\n【步骤6】计算各组重要性评分...")
    group_scores = []
    for group_key, group_data in comment_groups.items():
        importance = calculate_group_importance(group_data, high_freq_words, movie_keywords)
        group_scores.append({
            'group_key': group_key,
            'group_data': group_data,
            'importance': importance
        })
    
    # 按重要性排序
    group_scores.sort(key=lambda x: x['importance']['total_score'], reverse=True)
    
    print(f"   最重要的5个话题组:")
    for i, gs in enumerate(group_scores[:5]):
        imp = gs['importance']
        keywords = gs['group_data']['movie_keywords'][:3] if gs['group_data']['movie_keywords'] else ['无']
        high_freq = gs['group_data']['high_freq_words'][:3] if gs['group_data']['high_freq_words'] else ['无']
        print(f"      组{i+1}:")
        print(f"         - 评论数: {imp['group_size']} 条")
        print(f"         - 电影关键词: {', '.join(keywords)}")
        print(f"         - 高频词汇: {', '.join(high_freq)}")
        print(f"         - 综合重要性: {imp['total_score']:.2f}")
    
    # 筛选精评
    print(f"\n【步骤7】筛选精评...")
    start_time = time.time()
    elite_comments = select_elite_comments(df, movie_keywords, top_n=5)
    elite_time = time.time() - start_time
    
    print(f"   OK 筛选出 {len(elite_comments)} 条精评")
    print(f"   耗时: {elite_time:.4f}秒")
    print(f"\n   总耗时: {freq_time + group_time + elite_time:.4f}秒")
    
    # 显示精评结果
    print(f"\n" + "=" * 70)
    print("筛选结果 - 精评 (共{}条)".format(len(elite_comments)))
    print("=" * 70)
    
    for idx, (_, row) in enumerate(elite_comments.iterrows()):
        print(f"\n【精评 {idx + 1}】")
        print(f"   评论文本: {row['comment_content'][:100]}..." if len(row['comment_content']) > 100 else f"   评论文本: {row['comment_content']}")
        
        # 显示组信息
        group_size = row.get('group_size', 1)
        if group_size > 1:
            print(f"   [热点] 话题热度: 该话题共有 {group_size} 条相似评论（重复量高）")
        
        # 显示关键词
        group_keywords = row.get('group_keywords', '')
        if group_keywords:
            print(f"   [关键词] 匹配电影关键词: {group_keywords}")
        
        print(f"   用户评分: {row.get('user_score', '未评')}")
        print(f"   情感倾向: {row.get('sentiment', '中性')}")
        print(f"   综合评分: {row.get('total_score', 0):.2f}")
        print(f"   关键词匹配: {row.get('relevance_score', 0):.2f}")
        print(f"   内容质量: {row.get('quality_score', 0):.2f}")
        print(f"   情感强度: {row.get('sentiment_strength', 0):.2f}")
        print(f"   评论时间: {row.get('comment_time', '')}")
        print("-" * 60)
    
    # 算法对比分析
    print(f"\n" + "=" * 70)
    print("算法优化分析")
    print("=" * 70)
    print(f"""
原算法问题:
  - 时间复杂度: O(n²) 双重循环比较
  - 对于n=1000条评论，需要约50万次比较
  - 没有有效利用高频词汇信息

优化后算法:
  - 时间复杂度: O(n) 线性时间
  - 统计词汇频率: O(n)
  - 特征分组: O(n * k)，k为特征数(<<n)
  - 组重要性计算: O(m)，m为组数(<<n)

优化效果:
  - 对于1000条评论，从50万次比较降至约1000次操作
  - 优先选择包含高频词汇（重复量高）+ 电影关键词的评论
  - 从每个话题组选择最佳评论，确保代表性
    """)
    
    print(f"\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)
    
    return elite_comments

if __name__ == '__main__':
    test_optimized_elite_comments()
