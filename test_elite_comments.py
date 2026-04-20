#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试精评筛选功能"""

import os
import sys
import pandas as pd
import jieba
from collections import Counter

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
    detect_duplicate_comments,
    select_elite_comments
)

def test_elite_comments():
    """测试精评筛选功能"""
    print("=" * 60)
    print("测试精评筛选功能")
    print("=" * 60)
    
    # 读取CSV文件
    csv_path = os.path.join(current_dir, '豆瓣短评.csv')
    if not os.path.exists(csv_path):
        print(f"错误: 找不到CSV文件: {csv_path}")
        return
    
    print(f"\n1. 读取评论数据...")
    df = pd.read_csv(csv_path)
    print(f"   共 {len(df)} 条评论")
    
    # 显示前几条评论
    print(f"\n2. 前5条评论预览:")
    for idx, row in df.head(5).iterrows():
        print(f"   [{idx+1}] {row['comment_content'][:50]}...")
    
    # 提取所有评论内容
    print(f"\n3. 提取关键词...")
    all_comments = ' '.join(df['comment_content'].dropna().tolist())
    keywords = extract_keywords_from_comments(all_comments)
    
    print(f"   共提取 {len(keywords)} 个关键词")
    print(f"   前10个关键词:")
    for i, (word, weight) in enumerate(sorted(keywords.items(), key=lambda x: x[1], reverse=True)[:10]):
        print(f"      {i+1}. {word}: {weight:.2f}")
    
    # 测试单个评论的评分
    print(f"\n4. 测试单条评论评分计算...")
    sample_comment = df.iloc[0]['comment_content']
    sample_emotional = df.iloc[0]['emotional_score']
    
    relevance = calculate_comment_relevance(sample_comment, keywords)
    quality = calculate_comment_quality(sample_comment)
    sentiment_strength = calculate_sentiment_strength(sample_emotional)
    
    print(f"   示例评论: {sample_comment[:80]}...")
    print(f"   相关性评分: {relevance:.2f}")
    print(f"   质量评分: {quality:.2f}")
    print(f"   情感强度: {sentiment_strength:.2f}")
    
    # 测试重复检测
    print(f"\n5. 测试重复评论检测...")
    df_with_duplicates = detect_duplicate_comments(df.copy())
    duplicate_count = len(df_with_duplicates[df_with_duplicates['is_duplicate'] == True])
    print(f"   检测到 {duplicate_count} 条可能重复的评论")
    
    # 筛选精评
    print(f"\n6. 筛选精评...")
    elite_comments = select_elite_comments(df, keywords, top_n=5)
    
    print(f"\n" + "=" * 60)
    print("筛选结果 - 精评 (共{}条)".format(len(elite_comments)))
    print("=" * 60)
    
    for idx, (_, row) in enumerate(elite_comments.iterrows()):
        print(f"\n【精评 {idx + 1}】")
        print(f"   评论内容: {row['comment_content']}")
        print(f"   用户评分: {row.get('user_score', '未评')}")
        print(f"   情感倾向: {row.get('sentiment', '中性')}")
        print(f"   情感评分: {row.get('emotional_score', 0.5):.2f}")
        print(f"   综合评分: {row.get('total_score', 0):.2f}")
        print(f"   相关性: {row.get('relevance_score', 0):.2f}")
        print(f"   内容质量: {row.get('quality_score', 0):.2f}")
        print(f"   情感强度: {row.get('sentiment_strength', 0):.2f}")
        if row.get('duplicate_count', 1) > 1:
            print(f"   重复次数: {row.get('duplicate_count', 1)}")
        print(f"   评论时间: {row.get('comment_time', '')}")
        print("-" * 40)
    
    print(f"\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60)
    
    return elite_comments

if __name__ == '__main__':
    test_elite_comments()
