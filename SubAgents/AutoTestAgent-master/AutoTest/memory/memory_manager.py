import os
import json
from datetime import datetime
from typing import List, Dict, Optional, Any

class MemoryManager:
    """记忆系统管理器"""
    
    def __init__(self, base_dir: str = None):
        """初始化记忆管理器
        
        Args:
            base_dir: 记忆存储的基础目录
        """
        # 如果没有指定base_dir，使用绝对路径到项目根目录的memory文件夹
        if base_dir is None:
            # 获取当前文件的目录
            current_dir = os.path.dirname(os.path.abspath(__file__))
            # 向上一级到memory目录
            self.base_dir = current_dir
        else:
            self.base_dir = base_dir
        
        self.apps_dir = os.path.join(self.base_dir, "apps")
        self.summary_dir = os.path.join(self.base_dir, "summary")
        
        # 确保目录存在
        os.makedirs(self.apps_dir, exist_ok=True)
        os.makedirs(self.summary_dir, exist_ok=True)
    
    def _get_app_file(self, app_name: str) -> str:
        """获取应用的文件路径"""
        safe_app_name = "".join(c for c in app_name if c.isalnum() or c in "-_").strip()
        if not safe_app_name:
            safe_app_name = f"app_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        return os.path.join(self.apps_dir, f"{safe_app_name}.md")
    
    def add_memory(self, app_name: str, current_page: str, instruction: str, decision: str, execution_result: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """添加记忆
        
        Args:
            app_name: 应用名称
            current_page: 当前页面
            instruction: 指令
            decision: 决策动作
            execution_result: 执行结果
            metadata: 元数据
        
        Returns:
            bool: 是否添加成功
        """
        try:
            # 获取应用的文件
            file_path = self._get_app_file(app_name)
            
            # 准备记忆条目
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            memory_entry = f"## {timestamp}\n\n"
            memory_entry += f"**当前页面**: {current_page}\n\n"
            memory_entry += f"**指令**: {instruction}\n\n"
            memory_entry += f"**决策动作**: {decision}\n\n"
            memory_entry += f"**执行结果**: {execution_result}\n\n"
            
            if metadata:
                memory_entry += f"**元数据**: {json.dumps(metadata, ensure_ascii=False)}\n\n"
            
            # 读取现有内容
            existing_content = ""
            if os.path.exists(file_path):
                with open(file_path, "r", encoding="utf-8") as f:
                    existing_content = f.read()
            
            # 将新条目插入到文件开头
            new_content = memory_entry + existing_content
            
            # 写入文件
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            
            return True
        except Exception as e:
            print(f"添加记忆失败: {e}")
            return False
    

    
    def search_memory(self, keyword: str, app_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """搜索记忆
        
        Args:
            keyword: 搜索关键词
            app_name: 应用名称（可选）
        
        Returns:
            List[Dict[str, Any]]: 搜索结果
        """
        results = []
        
        # 搜索应用记忆
        for filename in os.listdir(self.apps_dir):
            if not filename.endswith(".md"):
                continue
            
            # 如果指定了应用名称，只搜索对应应用
            if app_name:
                safe_app_name = "".join(c for c in app_name if c.isalnum() or c in "-_").strip()
                if safe_app_name not in filename:
                    continue
            
            file_path = os.path.join(self.apps_dir, filename)
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                
                # 检查关键词
                if keyword.lower() in content.lower():
                    results.append({
                        "type": "app",
                        "app_name": filename[:-3],
                        "content": content,
                        "path": file_path
                    })
            except Exception as e:
                print(f"读取文件失败 {file_path}: {e}")
        
        return results
    
    def get_app_memory(self, app_name: str) -> Optional[str]:
        """获取指定应用的记忆
        
        Args:
            app_name: 应用名称
        
        Returns:
            Optional[str]: 应用的记忆内容
        """
        file_path = self._get_app_file(app_name)
        if not os.path.exists(file_path):
            return None
        
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"读取应用记忆失败: {e}")
            return None
    
    def generate_app_summary(self, app_name: str) -> Optional[str]:
        """生成应用总结
        
        Args:
            app_name: 应用名称
        
        Returns:
            Optional[str]: 总结内容
        """
        file_path = self._get_app_file(app_name)
        if not os.path.exists(file_path):
            return None
        
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            # 生成总结内容
            summary = f"# {app_name} 应用总结\n\n"
            summary += "## 应用操作记录\n\n"
            summary += content
            summary += f"\n## 总结时间\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            
            # 保存总结
            safe_app_name = "".join(c for c in app_name if c.isalnum() or c in "-_").strip()
            if not safe_app_name:
                safe_app_name = f"app_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            summary_file = os.path.join(self.summary_dir, f"{safe_app_name}_summary.md")
            with open(summary_file, "w", encoding="utf-8") as f:
                f.write(summary)
            
            return summary
        except Exception as e:
            print(f"生成应用总结失败: {e}")
            return None
    
    def get_app_summary(self, app_name: str) -> Optional[str]:
        """获取应用的总结
        
        Args:
            app_name: 应用名称
        
        Returns:
            Optional[str]: 总结内容
        """
        try:
            # 生成总结文件路径
            safe_app_name = "".join(c for c in app_name if c.isalnum() or c in "-_").strip()
            if not safe_app_name:
                safe_app_name = f"app_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            summary_file = os.path.join(self.summary_dir, f"{safe_app_name}_summary.md")
            
            # 检查总结文件是否存在
            if not os.path.exists(summary_file):
                # 如果总结文件不存在，生成一个新的总结
                return self.generate_app_summary(app_name)
            
            # 读取总结文件内容
            with open(summary_file, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"获取应用总结失败: {e}")
            return None
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计信息
        
        Returns:
            Dict[str, Any]: 统计信息
        """
        stats = {
            "app_files": 0,
            "summary_files": 0,
            "total_size": 0
        }
        
        # 统计应用记忆
        for filename in os.listdir(self.apps_dir):
            if filename.endswith(".md"):
                stats["app_files"] += 1
                file_path = os.path.join(self.apps_dir, filename)
                stats["total_size"] += os.path.getsize(file_path)
        
        # 统计总结
        for filename in os.listdir(self.summary_dir):
            if filename.endswith(".md"):
                stats["summary_files"] += 1
                file_path = os.path.join(self.summary_dir, filename)
                stats["total_size"] += os.path.getsize(file_path)
        
        return stats
    
    def search_memory_hybrid(self, query: str, app_name: Optional[str] = None, top_k: int = 5) -> List[Dict[str, Any]]:
        """混合搜索（关键词搜索 + 向量搜索）
        
        Args:
            query: 搜索查询
            app_name: 应用名称（可选）
            top_k: 返回结果数量
        
        Returns:
            List[Dict[str, Any]]: 搜索结果
        """
        # 首先进行关键词搜索
        keyword_results = self.search_memory(query, app_name)
        
        # 这里可以添加向量搜索逻辑
        # 由于没有向量模型，暂时只返回关键词搜索结果
        # 实际应用中可以使用Sentence-BERT等模型生成嵌入向量
        
        # 排序并返回前top_k结果
        # 这里简单按匹配度排序（基于关键词出现次数）
        def get_match_score(result):
            content = result["content"].lower()
            query_lower = query.lower()
            return content.count(query_lower)
        
        sorted_results = sorted(keyword_results, key=get_match_score, reverse=True)
        return sorted_results[:top_k]


# 全局记忆管理器实例
memory_manager = MemoryManager()
