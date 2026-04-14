"""
记忆数据库模块
实现SQLite数据库和Hnswlib向量索引的存储与检索功能
"""
import sqlite3
import json
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import os

# 尝试导入hnswlib
try:
    import hnswlib
    HNSWLIB_AVAILABLE = True
except ImportError:
    HNSWLIB_AVAILABLE = False
    print("Warning: hnswlib not installed, vector search will be disabled")

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False
    print("Warning: numpy not installed")


class MemoryDatabase:
    """记忆数据库类，处理对话历史和健康记录的存储与检索"""

    def __init__(self, db_path: str = "data/elderly_care.db", index_path: str = "data/index.bin"):
        """
        初始化记忆数据库

        Args:
            db_path: SQLite数据库文件路径
            index_path: Hnswlib向量索引文件路径
        """
        self.db_path = db_path
        self.index_path = index_path
        self.vector_enabled = HNSWLIB_AVAILABLE and NUMPY_AVAILABLE

        # 确保data目录存在
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)

        # 初始化SQLite数据库
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_db()

        # 初始化向量索引（假设使用768维向量，如BGE模型）
        self.dim = 768
        self.index = None
        if self.vector_enabled:
            self._init_vector_index()

    def _init_db(self):
        """初始化SQLite数据库表结构"""
        cursor = self.conn.cursor()

        # 对话历史表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                session_id TEXT DEFAULT 'default'
            )
        """)

        # 健康记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS health_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_type TEXT NOT NULL,
                value TEXT NOT NULL,
                unit TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                notes TEXT
            )
        """)

        # 用药提醒表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS medication_reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                medicine_name TEXT NOT NULL,
                dosage TEXT NOT NULL,
                frequency TEXT NOT NULL,
                time_slot TEXT,
                last_taken DATETIME,
                next_due DATETIME,
                is_active BOOLEAN DEFAULT 1
            )
        """)

        # 紧急联系人表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS emergency_contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                relationship TEXT,
                priority INTEGER DEFAULT 0
            )
        """)

        # 用户配置表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE NOT NULL,
                value TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.conn.commit()

    def _init_vector_index(self):
        """初始化Hnswlib向量索引"""
        if not self.vector_enabled:
            return

        self.index = hnswlib.Index(space='cosine', dim=self.dim)

        # 加载已有索引或创建新的
        if os.path.exists(self.index_path):
            self.index.load_index(self.index_path)
        else:
            # 初始化新索引，最大容量10000个元素
            self.index.init_index(max_elements=10000, ef_construction=100, M=16)

    def add_conversation(self, role: str, content: str, session_id: str = "default",
                        embedding: Optional['np.ndarray'] = None) -> int:
        """
        添加对话记录

        Args:
            role: 角色（user/assistant）
            content: 对话内容
            session_id: 会话ID
            embedding: 文本嵌入向量（用于语义检索）

        Returns:
            记录ID
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO conversations (role, content, session_id)
            VALUES (?, ?, ?)
        """, (role, content, session_id))
        self.conn.commit()

        record_id = cursor.lastrowid

        # 如果提供了嵌入向量且向量功能可用，添加到向量索引
        if embedding is not None and self.vector_enabled:
            self._add_to_vector_index(record_id, embedding, content)

        return record_id

    def _add_to_vector_index(self, record_id: int, embedding: np.ndarray, content: str):
        """添加向量到Hnswlib索引"""
        vector = np.asarray(embedding, dtype=np.float32).reshape(1, -1)
        self.index.add_items(vector, np.array([record_id], dtype=np.int64))

        # 保存索引到文件
        self.index.save_index(self.index_path)

    def search_similar_conversations(self, query_embedding: 'np.ndarray',
                                     top_k: int = 5) -> List[Dict]:
        """
        基于语义相似度搜索对话历史

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量

        Returns:
            相似对话列表
        """
        if not self.vector_enabled or self.index is None:
            return []

        if self.index.get_current_count() == 0:
            return []

        query = np.asarray(query_embedding, dtype=np.float32).reshape(1, -1)
        labels, distances = self.index.knn_query(query, k=top_k)

        results = []
        cursor = self.conn.cursor()

        for label, distance in zip(labels[0], distances[0]):
            cursor.execute("""
                SELECT role, content, timestamp FROM conversations WHERE id = ?
            """, (int(label),))

            row = cursor.fetchone()
            if row:
                results.append({
                    'role': row[0],
                    'content': row[1],
                    'timestamp': row[2],
                    'similarity': 1 - distance  # 转换为相似度
                })

        return results

    def search_similar(self, query_embedding: 'np.ndarray', top_k: int = 5) -> List[Dict]:
        return self.search_similar_conversations(query_embedding=query_embedding, top_k=top_k)

    def get_recent_conversations(self, session_id: str = "default",
                                 limit: int = 10) -> List[Dict]:
        """获取最近的对话记录"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT role, content, timestamp FROM conversations
            WHERE session_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (session_id, limit))

        return [{'role': row[0], 'content': row[1], 'timestamp': row[2]}
                for row in cursor.fetchall()]

    def add_health_record(self, record_type: str, value: str, unit: str = "",
                         notes: str = "") -> int:
        """
        添加健康记录

        Args:
            record_type: 记录类型（血压/血糖/心率等）
            value: 数值
            unit: 单位
            notes: 备注

        Returns:
            记录ID
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO health_records (record_type, value, unit, notes)
            VALUES (?, ?, ?, ?)
        """, (record_type, value, unit, notes))
        self.conn.commit()
        return cursor.lastrowid

    def get_recent_health_records(self, record_type: str = "",
                                  limit: int = 10) -> List[Dict]:
        """获取最近的健康记录"""
        cursor = self.conn.cursor()

        if record_type:
            cursor.execute("""
                SELECT record_type, value, unit, timestamp, notes
                FROM health_records
                WHERE record_type = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (record_type, limit))
        else:
            cursor.execute("""
                SELECT record_type, value, unit, timestamp, notes
                FROM health_records
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

        return [{
            'record_type': row[0],
            'value': row[1],
            'unit': row[2],
            'timestamp': row[3],
            'notes': row[4]
        } for row in cursor.fetchall()]

    def add_medication_reminder(self, medicine_name: str, dosage: str,
                               frequency: str, time_slot: str = "") -> int:
        """添加用药提醒"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO medication_reminders
            (medicine_name, dosage, frequency, time_slot)
            VALUES (?, ?, ?, ?)
        """, (medicine_name, dosage, frequency, time_slot))
        self.conn.commit()
        return cursor.lastrowid

    def get_active_medications(self) -> List[Dict]:
        """获取当前有效的用药提醒"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT medicine_name, dosage, frequency, time_slot, next_due
            FROM medication_reminders
            WHERE is_active = 1
            ORDER BY next_due
        """)

        return [{
            'medicine_name': row[0],
            'dosage': row[1],
            'frequency': row[2],
            'time_slot': row[3],
            'next_due': row[4]
        } for row in cursor.fetchall()]

    def add_emergency_contact(self, name: str, phone: str,
                             relationship: str = "") -> int:
        """添加紧急联系人"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO emergency_contacts (name, phone, relationship)
            VALUES (?, ?, ?)
        """, (name, phone, relationship))
        self.conn.commit()
        return cursor.lastrowid

    def get_emergency_contacts(self) -> List[Dict]:
        """获取紧急联系人列表"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT name, phone, relationship, priority
            FROM emergency_contacts
            ORDER BY priority DESC
        """)

        return [{
            'name': row[0],
            'phone': row[1],
            'relationship': row[2],
            'priority': row[3]
        } for row in cursor.fetchall()]

    def set_config(self, key: str, value: str):
        """设置用户配置"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO user_config (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
        """, (key, value))
        self.conn.commit()

    def get_config(self, key: str) -> Optional[str]:
        """获取用户配置"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT value FROM user_config WHERE key = ?
        """, (key,))
        result = cursor.fetchone()
        return result[0] if result else None

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()


# 便捷函数：创建全局数据库实例
_db_instance = None

def get_database() -> MemoryDatabase:
    """获取全局数据库实例"""
    global _db_instance
    if _db_instance is None:
        _db_instance = MemoryDatabase()
    return _db_instance
