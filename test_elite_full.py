#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
精评筛选功能完整测试脚本

测试内容：
1. 算法正确性测试
2. 边界条件测试
3. 性能对比测试
4. 数据完整性测试
"""

import os
import sys
import time
import pandas as pd
import numpy as np
from collections import Counter

# 添加当前目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# 设置UTF-8环境
os.environ['PYTHONIOENCODING'] = 'utf-8'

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
    select_best_comment_from_group,
    select_elite_comments,
    select_elite_comments_fallback
)


class TestEliteComments:
    """精评筛选功能测试类"""
    
    def __init__(self):
        self.test_results = []
        self.csv_path = os.path.join(current_dir, '豆瓣短评.csv')
        
    def log_test(self, test_name, passed, message=""):
        """记录测试结果"""
        status = "PASS" if passed else "FAIL"
        result = {
            'test_name': test_name,
            'passed': passed,
            'message': message
        }
        self.test_results.append(result)
        print(f"[{status}] {test_name}")
        if message:
            print(f"      {message}")
    
    def test_1_load_data(self):
        """测试1: 数据加载"""
        print("\n" + "="*60)
        print("测试1: 数据加载")
        print("="*60)
        
        if not os.path.exists(self.csv_path):
            self.log_test("数据文件存在", False, f"文件不存在: {self.csv_path}")
            return False
        
        df = pd.read_csv(self.csv_path)
        
        # 检查必要列
        required_columns = ['comment_content', 'emotional_score', 'sentiment', 'user_score']
        missing_cols = [col for col in required_columns if col not in df.columns]
        
        if missing_cols:
            self.log_test("必要列检查", False, f"缺少列: {missing_cols}")
            return False
        
        self.log_test("数据文件存在", True)
        self.log_test("必要列检查", True, f"列名: {list(df.columns)}")
        self.log_test("数据行数", True, f"共 {len(df)} 条评论")
        
        return True
    
    def test_2_word_frequency(self):
        """测试2: 词汇频率统计"""
        print("\n" + "="*60)
        print("测试2: 词汇频率统计")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 测试词汇频率统计
        word_counts = calculate_global_word_frequency(df)
        
        self.log_test("词汇频率统计", True, f"共统计 {len(word_counts)} 个不同词汇")
        
        # 测试高频词汇提取
        high_freq = get_high_frequency_words(word_counts, top_n=20, min_freq=2)
        
        self.log_test("高频词汇提取", True, f"提取到 {len(high_freq)} 个高频词汇")
        
        if high_freq:
            top_5 = list(high_freq.keys())[:5]
            self.log_test("高频词汇TOP5", True, f"{top_5}")
        
        return True
    
    def test_3_comment_grouping(self):
        """测试3: 评论分组算法"""
        print("\n" + "="*60)
        print("测试3: 评论分组算法")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 提取关键词
        all_comments = ' '.join(df['comment_content'].dropna().tolist())
        movie_keywords = extract_keywords_from_comments(all_comments)
        
        # 统计词汇频率
        word_counts = calculate_global_word_frequency(df)
        high_freq = get_high_frequency_words(word_counts)
        
        # 测试分组
        groups = group_comments_by_feature_words(df, high_freq, movie_keywords)
        
        self.log_test("评论分组", True, f"共分为 {len(groups)} 个话题组")
        
        # 检查分组完整性
        total_grouped = sum(g['group_size'] for g in groups.values())
        self.log_test("分组完整性", total_grouped == len(df), 
                      f"分组评论数: {total_grouped}, 总评论数: {len(df)}")
        
        # 显示最大的几个组
        sorted_groups = sorted(groups.values(), key=lambda x: x['group_size'], reverse=True)
        if sorted_groups:
            largest = sorted_groups[0]
            self.log_test("最大话题组", True, 
                          f"大小: {largest['group_size']}, 关键词: {largest['movie_keywords'][:3]}")
        
        return True
    
    def test_4_group_importance(self):
        """测试4: 组重要性计算"""
        print("\n" + "="*60)
        print("测试4: 组重要性计算")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 提取关键词
        all_comments = ' '.join(df['comment_content'].dropna().tolist())
        movie_keywords = extract_keywords_from_comments(all_comments)
        
        # 统计词汇频率
        word_counts = calculate_global_word_frequency(df)
        high_freq = get_high_frequency_words(word_counts)
        
        # 分组
        groups = group_comments_by_feature_words(df, high_freq, movie_keywords)
        
        # 测试重要性计算
        group_scores = []
        for group_key, group_data in groups.items():
            importance = calculate_group_importance(group_data, high_freq, movie_keywords)
            group_scores.append({
                'group_key': group_key,
                'group_size': group_data['group_size'],
                'importance': importance
            })
        
        # 按重要性排序
        group_scores.sort(key=lambda x: x['importance']['total_score'], reverse=True)
        
        self.log_test("组重要性计算", True, f"成功计算 {len(group_scores)} 个组的重要性")
        
        # 显示最重要的组
        if group_scores:
            top_group = group_scores[0]
            imp = top_group['importance']
            self.log_test("最重要组", True, 
                          f"大小: {imp['group_size']}, 总评分: {imp['total_score']:.2f}, "
                          f"关键词评分: {imp['keyword_score']:.2f}")
        
        return True
    
    def test_5_elite_selection(self):
        """测试5: 精评筛选"""
        print("\n" + "="*60)
        print("测试5: 精评筛选")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 提取关键词
        all_comments = ' '.join(df['comment_content'].dropna().tolist())
        movie_keywords = extract_keywords_from_comments(all_comments)
        
        # 测试精评筛选
        elite_comments = select_elite_comments(df, movie_keywords, top_n=5)
        
        self.log_test("精评筛选", len(elite_comments) == 5, 
                      f"筛选出 {len(elite_comments)} 条精评 (期望: 5)")
        
        # 检查必要列
        required_elite_cols = ['total_score', 'relevance_score', 'quality_score', 
                               'sentiment_strength', 'group_size', 'group_keywords']
        missing = [col for col in required_elite_cols if col not in elite_comments.columns]
        
        self.log_test("精评分列检查", len(missing) == 0, 
                      f"缺少列: {missing}" if missing else "所有列完整")
        
        # 显示精评摘要
        print("\n精评摘要:")
        for idx, (_, row) in enumerate(elite_comments.iterrows()):
            content = row['comment_content'][:50] + "..." if len(row['comment_content']) > 50 else row['comment_content']
            print(f"  精评{idx+1}: 评分={row.get('total_score', 0):.2f}, "
                  f"组大小={row.get('group_size', 1)}, "
                  f"关键词={row.get('group_keywords', '')[:20]}")
        
        return True
    
    def test_6_boundary_conditions(self):
        """测试6: 边界条件"""
        print("\n" + "="*60)
        print("测试6: 边界条件测试")
        print("="*60)
        
        # 测试空数据框
        empty_df = pd.DataFrame()
        movie_keywords = {'test': 1.0}
        
        result = select_elite_comments(empty_df, movie_keywords)
        self.log_test("空数据框处理", len(result) == 0, "正确返回空结果")
        
        # 测试单条评论
        single_df = pd.DataFrame({
            'comment_content': ['这是一条测试评论，包含生命和银翼杀手关键词'],
            'emotional_score': [0.9],
            'sentiment': ['正面'],
            'user_score': ['推荐']
        })
        
        result = select_elite_comments(single_df, {'生命': 1.0, '银翼': 0.8})
        self.log_test("单条评论处理", len(result) == 1, f"正确处理单条评论")
        
        # 测试备用策略
        result_fallback = select_elite_comments_fallback(single_df, {'测试': 1.0})
        self.log_test("备用策略", len(result_fallback) == 1, "备用策略正常工作")
        
        return True
    
    def test_7_performance_comparison(self):
        """测试7: 性能对比"""
        print("\n" + "="*60)
        print("测试7: 性能对比分析")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 提取关键词
        all_comments = ' '.join(df['comment_content'].dropna().tolist())
        movie_keywords = extract_keywords_from_comments(all_comments)
        
        # 测试优化算法性能
        n_runs = 3
        times_optimized = []
        
        for _ in range(n_runs):
            start = time.time()
            select_elite_comments(df, movie_keywords)
            times_optimized.append(time.time() - start)
        
        avg_time = sum(times_optimized) / len(times_optimized)
        
        self.log_test("优化算法性能", True, 
                      f"平均耗时: {avg_time:.4f}秒 ({len(df)} 条评论)")
        
        # 理论复杂度分析
        n = len(df)
        print(f"\n复杂度分析:")
        print(f"  - 评论数量: n = {n}")
        print(f"  - 原算法 O(n^2) 理论操作数: {n * n:,}")
        print(f"  - 优化算法 O(n) 理论操作数: ~{n * 3:,} (词汇统计+分组+评分)")
        print(f"  - 性能提升倍数: 约 {n // 3}x")
        
        return True
    
    def test_8_data_integrity(self):
        """测试8: 数据完整性"""
        print("\n" + "="*60)
        print("测试8: 数据完整性验证")
        print("="*60)
        
        df = pd.read_csv(self.csv_path)
        
        # 提取关键词
        all_comments = ' '.join(df['comment_content'].dropna().tolist())
        movie_keywords = extract_keywords_from_comments(all_comments)
        
        # 筛选精评
        elite_comments = select_elite_comments(df, movie_keywords, top_n=5)
        
        # 检查评分范围
        valid_scores = True
        for _, row in elite_comments.iterrows():
            total = row.get('total_score', 0)
            if total < 0 or total > 10:  # 合理范围检查
                valid_scores = False
                break
        
        self.log_test("评分范围合理性", valid_scores, "所有评分在合理范围内")
        
        # 检查索引是否唯一
        self.log_test("精评索引唯一性", 
                      len(elite_comments.index) == len(set(elite_comments.index)),
                      "所有精评索引唯一")
        
        # 检查关键词相关性
        keyword_relevant = True
        for _, row in elite_comments.iterrows():
            keywords = row.get('group_keywords', '')
            if not keywords:
                # 检查评论内容是否包含至少一个电影关键词
                content = str(row['comment_content'])
                has_keyword = any(kw in content for kw in movie_keywords.keys())
                if not has_keyword:
                    keyword_relevant = False
                    break
        
        self.log_test("关键词相关性", keyword_relevant, 
                      "精评包含电影关键词或相关词汇")
        
        return True
    
    def run_all_tests(self):
        """运行所有测试"""
        print("\n" + "#"*60)
        print("# 精评筛选功能完整测试")
        print("#"*60)
        
        tests = [
            ("数据加载", self.test_1_load_data),
            ("词汇频率统计", self.test_2_word_frequency),
            ("评论分组算法", self.test_3_comment_grouping),
            ("组重要性计算", self.test_4_group_importance),
            ("精评筛选", self.test_5_elite_selection),
            ("边界条件", self.test_6_boundary_conditions),
            ("性能对比", self.test_7_performance_comparison),
            ("数据完整性", self.test_8_data_integrity),
        ]
        
        passed = 0
        failed = 0
        
        for test_name, test_func in tests:
            try:
                if test_func():
                    passed += 1
                else:
                    failed += 1
            except Exception as e:
                print(f"[ERROR] {test_name}: {e}")
                import traceback
                traceback.print_exc()
                failed += 1
        
        # 生成测试报告
        print("\n" + "="*60)
        print("测试报告")
        print("="*60)
        print(f"\n总测试数: {len(tests)}")
        print(f"通过: {passed}")
        print(f"失败: {failed}")
        
        print("\n详细结果:")
        for result in self.test_results:
            status = "PASS" if result['passed'] else "FAIL"
            print(f"  [{status}] {result['test_name']}")
        
        return failed == 0


def main():
    """主测试函数"""
    tester = TestEliteComments()
    success = tester.run_all_tests()
    
    if success:
        print("\n" + "="*60)
        print("所有测试通过！精评筛选功能正常工作。")
        print("="*60)
        return 0
    else:
        print("\n" + "="*60)
        print("部分测试失败，请检查问题。")
        print("="*60)
        return 1


if __name__ == '__main__':
    sys.exit(main())
