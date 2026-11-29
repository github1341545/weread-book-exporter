#!/usr/bin/env python3
"""
单元测试：验证续传索引计算逻辑的 bug 修复
"""
import unittest
from crawl_weread import calc_resume_cat_idx, norm


class TestCalcResumeCatIdx(unittest.TestCase):
    """测试续传索引计算函数"""
    
    def test_normal_resume(self):
        """正常续传：已完成章节在目录第 5 项，应从第 6 项继续"""
        catalog = ["扉页", "版权信息", "推荐序一", "推荐序二", "推荐序三", "第1章"]
        completed_titles = ["推荐序三"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 5, f"期望从索引 5 继续，实际返回 {result}")
    
    def test_bug_scenario_not_found(self):
        """
        BUG 场景：已完成章节标题在目录中找不到
        修复前会错误返回 n（目录长度），修复后应返回 0（从头开始）
        """
        catalog = ["扉页", "版权信息", "推荐序一", "推荐序二"]
        completed_titles = ["不存在的章节"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 0, f"找不到匹配时应返回 0，实际返回 {result}")
    
    def test_all_completed(self):
        """全部完成：已完成章节是目录最后一项"""
        catalog = ["扉页", "版权信息", "推荐序一"]
        completed_titles = ["推荐序一"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 3, f"最后一项完成应返回 3，实际返回 {result}")
    
    def test_empty_completed_titles(self):
        """空已完成列表：应从头开始"""
        catalog = ["扉页", "版权信息", "推荐序一"]
        completed_titles = []
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 0, f"空列表应返回 0，实际返回 {result}")
    
    def test_empty_catalog(self):
        """空目录：应从头开始"""
        catalog = []
        completed_titles = ["推荐序一"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 0, f"空目录应返回 0，实际返回 {result}")
    
    def test_fuzzy_match_prefix(self):
        """模糊匹配：已完成标题是目录项的前缀"""
        catalog = ["扉页", "推荐序一 改变一生的智慧之书", "推荐序二"]
        completed_titles = ["推荐序一 改变一生的智慧之书"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 2, f"模糊匹配应成功，期望索引 2，实际返回 {result}")
    
    def test_multiple_completed_titles(self):
        """多个已完成章节：应基于最后一个计算"""
        catalog = ["扉页", "推荐序一", "推荐序二", "推荐序三", "第1章"]
        completed_titles = ["扉页", "推荐序一", "推荐序二"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 3, f"应基于最后一个章节计算，期望 3，实际返回 {result}")
    
    def test_special_characters_normalization(self):
        """特殊字符规范化：空格、标点等应被忽略"""
        catalog = ["扉页", "推荐序一：改变一生", "推荐序二"]
        completed_titles = ["推荐序一改变一生"]
        
        result = calc_resume_cat_idx(completed_titles, catalog)
        
        self.assertEqual(result, 2, f"特殊字符规范化后应匹配，期望 2，实际返回 {result}")


class TestNorm(unittest.TestCase):
    """测试 norm 函数"""
    
    def test_remove_spaces(self):
        self.assertEqual(norm("推荐 序 一"), "推荐序一")
    
    def test_remove_punctuation(self):
        self.assertEqual(norm("推荐序一：改变一生"), "推荐序一改变一生")
    
    def test_empty_string(self):
        self.assertEqual(norm(""), "")
        self.assertEqual(norm(None), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
