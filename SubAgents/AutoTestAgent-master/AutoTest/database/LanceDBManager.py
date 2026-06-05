import os
import time

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import torch

torch.set_num_threads(1)

from sentence_transformers import SentenceTransformer
import lancedb
import pandas as pd
from typing import List, Dict, Optional



class LanceDBManager:
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(
            self,
            model_path: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bge_large"),
            db_uri: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lancedb_bge_db"),
            table_name: str = "bge_rag_docs"
    ):
        if self._initialized:
            return
        start_time = time.time()

        self.model_path = model_path
        self.db_uri = db_uri
        self.table_name = table_name

        print("🚀 加载 BGE 模型...")
        self.model = SentenceTransformer(self.model_path)
        print("✅ 模型加载成功！")

        # 连接数据库（单例）
        self.db = lancedb.connect(self.db_uri)
        self.table = self.db.open_table(self.table_name)

        self._initialized = True
        print("初始化耗时", time.time()-start_time)


    def insert_documents(self, docs: List[Dict[str, str]]):
        """
        插入文档列表，每条文档需包含 'text' 字段。
        会覆盖已有同名表。
        """
        if not docs:
            print("⚠️ 无文档可插入")
            return

        print(f"\n🧠 生成向量并写入 LanceDB（共 {len(docs)} 条）...")

        texts = [d["text"] for d in docs]
        embeddings = self.model.encode(texts, normalize_embeddings=True)

        df = pd.DataFrame(docs)
        df["vector"] = embeddings.tolist()

        # 覆盖创建新表
        if self.table_name in self.db.table_names():
            self.db.drop_table(self.table_name)

        self.db.create_table(self.table_name, data=df, mode="overwrite")
        print(f"✅ 已写入 {len(df)} 条记录到表 '{self.table_name}'")

    def search(
            self,
            query: str,
            limit: int = 2,
            where: Optional[str] = None
    ) -> pd.DataFrame:
        """
        执行向量相似性搜索。

        Args:
            query: 查询文本
            limit: 返回结果数量
            where: 可选的 SQL-like 过滤条件（如 "category = 'video'"）

        Returns:
            包含匹配结果的 pandas DataFrame
        """
        query_vec = self.model.encode([query], normalize_embeddings=True)[0]

        builder = self.table.search(query_vec).limit(limit)
        if where:
            builder = builder.where(where)
        rag = ""
        for idx, item in enumerate(builder.to_pandas()['text']):
            if idx > 0:
                rag += "并且" + item
            else:
                rag += item
        return rag


# ======================
# 使用示例
# ======================
if __name__ == "__main__":
    # 初始化（单例）
    db_manager = LanceDBManager()
    db_manager_large = LanceDBManager()

    # 查询
    results = db_manager_large.search("打开抖音,查找合集视频（feed或搜索）,点击合集视频,等待当前视频播放完,然后结束", limit=2)
    results_small = db_manager.search("打开抖音,查找合集视频（feed或搜索）,点击合集视频,等待当前视频播放完,然后结束",
                                      limit=2)
