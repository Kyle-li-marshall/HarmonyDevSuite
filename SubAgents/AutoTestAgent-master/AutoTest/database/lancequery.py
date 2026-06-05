# bge_lancedb_retrieval.py

import os
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import torch
torch.set_num_threads(1)

from sentence_transformers import SentenceTransformer
import lancedb
import pandas as pd

# === 配置 ===
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bge_large")        # 你的 BGE 模型路径
DB_URI = "./lancedb_bge_db"                # LanceDB 存储路径
TABLE_NAME = "bge_rag_docs"

# === 1. 加载 BGE 模型 ===
print("🚀 加载 BGE 模型...")
model = SentenceTransformer(MODEL_PATH)
print("✅ 模型加载成功！")
# 连接数据库（单例）
db = lancedb.connect(DB_URI)


# # === 2. 准备示例数据 ===
docs = [
    {"text": "1.跳过点击长视频tab步骤"},
    {"text": "1.查找热点小黄条需要通过滑动顶部标签进入热点查看热点视频并且滑动最多执行3次"},
    {"text": "1.查找合集视频：搜索框输入”巴克什“并且在后续视频播放成功即可结束任务不需要等待视频播放完"},
    {"text": "1.查找标题较长视频可通过上下滑动切换视频查找。2.如果进入了直播页面则返回。3.不要执行已经执行过的步骤。4.找到标题带有展开按钮的直接执行点击展开操作"},
    {"text": "1.滑动操作只执行3次并且点击暂停视频可通过点击屏幕中间实现"},
    {"text": "1.点击经验tab可通过左右滑动顶部标签找到并且滑动操作只执行3次"},
    {"text": "1.多个主播正在开播的直播间可通过搜索pk直播找到并且滑动操作只执行3次"},

    {"text": "1.滑动推荐feed,查找直播预览执行建议：可通过搜索直播进入"},
    {"text": "1.直播标签需要滑动顶部标签找到"},
    {"text": "1.滑动3次依然找不到【直播中】可以通过搜索直播间来进入。2.用户头像需要进入直播间点击"},

    {"text": "1.进入直播间可通过搜索直播找到并且查看关注状态可通过点击头像进入主页查看并且已关注则直接结束任务"},
    {"text": "1.双击屏幕点赞,重复多次点赞只执行2次"},
    {"text": "1.在线观众榜单就是右上角的数字。2.直播间可通过搜索直播间进入"},

    {"text": "1.进入直播间可通过搜索直播找到并且具体的礼物需要先向下滑动查找到顶部再向上查找并且Thuglife就是墨镜"},
    {"text": "1.随机设置3项其他资料:优先选择设置简介、性别和生日。"},
    {"text": "1.删除可在作品中点击右下角的三个点然后向左滑动底部弹窗选项找到"},

    {"text": "1.切换不同滤镜效果和切换不同美颜效果只需要切换2次即可。2.拍摄视频前需要先点屏幕中间才能回到拍摄界面"},
    {"text": "1.手机里没有视频和图片时直接结束"},

    {"text": "1.“音乐跑马灯”就是右下角分享按钮下方的圆形图标。2.跳过“用另外一个账号检查”直接结束"},
    {"text": "1.进入“我”即可找到草稿箱"},
    {"text": "1.直播间可通过搜索直播间进入。2.查看当前抖币数值需点击右下角礼物图标进入"},
    {"text": "1.点击编辑资料,点击修改头像,选择新头像,随机设置3项其他资料:优先选择设置简介、性别和生日"},
    {"text": "1.点击热点tab需滑动顶部标签找到"}

]

docs1 = [
    {"text": "执行建议：1.直播间可通过搜索直播间进入。2.查看当前抖币数值需点击右下角礼物图标进入"},
    {"text": "点击编辑资料,点击修改头像,选择新头像,随机设置3项其他资料:优先选择设置简介、性别和生日。"}
]
#
def insert_data(docs):
    # === 3. 生成向量并存入 LanceDB ===
    print("\n🧠 生成向量并写入 LanceDB...")

    # 生成 embeddings（归一化）
    texts = [d["text"] for d in docs]
    embeddings = model.encode(texts, normalize_embeddings=True)

    # 构建 DataFrame（LanceDB 要求）
    df = pd.DataFrame(docs)
    df["vector"] = embeddings.tolist()  # 必须转为 list

    # 写入 LanceDB
    db = lancedb.connect(DB_URI)
    if TABLE_NAME in db.table_names():
        db.drop_table(TABLE_NAME)

    table = db.create_table(TABLE_NAME, data=df, mode="overwrite")
    print(f"✅ 已写入 {len(df)} 条记录到 LanceDB")




def get_table():
    """始终返回最新的 table 对象（关键！）"""
    return db.open_table(TABLE_NAME)


def search(query: str, limit: int = 20, where: str = None):
    """实时检索（每次查询都读取最新数据）"""
    query_vec = model.encode([query], normalize_embeddings=True)[0]
    table = get_table()  # 👈 每次都重新获取最新表

    builder = table.search(query_vec).limit(limit)
    if where:
        builder = builder.where(where)

    return builder.to_pandas()
# table = get_table()
# table.delete(where="true")
# insert_data(docs)
# # === 5. 演示查询 ===
# print("\n🔍 示例 1：通用查询")
# results = search("打开抖音，挨个前面三层页面点一遍", limit=30)
# print(results[["text", "_distance"]])
insert_data(docs)
