from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(path: Path, readonly: bool = False) -> sqlite3.Connection:
    if not readonly:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path.as_uri() + "?mode=ro" if readonly else str(path), uri=readonly)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("PRAGMA cache_size=-8192")
    if readonly:
        db.execute("PRAGMA query_only=ON")
    return db


def create_catalog(db: sqlite3.Connection) -> None:
    db.executescript("""
        CREATE TABLE files (
            path TEXT PRIMARY KEY, module TEXT NOT NULL, shard INTEGER NOT NULL,
            language TEXT, size INTEGER, mtime_ns INTEGER, ctime_ns INTEGER,
            mode TEXT, sha256 TEXT, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE nodes (
            uid TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
            qualified_name TEXT NOT NULL, path TEXT, module TEXT NOT NULL,
            start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, signature TEXT NOT NULL,
            metadata TEXT NOT NULL
        );
        CREATE INDEX nodes_name ON nodes(name);
        CREATE INDEX nodes_qualified ON nodes(qualified_name);
        CREATE INDEX nodes_path ON nodes(path, start_line, end_line);
        CREATE INDEX nodes_module ON nodes(module);
        CREATE VIRTUAL TABLE symbols USING fts5(uid UNINDEXED, text, tokenize='unicode61');
        CREATE TABLE refs (
            id INTEGER PRIMARY KEY, src TEXT NOT NULL, target TEXT NOT NULL, kind TEXT NOT NULL,
            path TEXT NOT NULL, line INTEGER NOT NULL, evidence TEXT NOT NULL, metadata TEXT NOT NULL
        );
        CREATE INDEX refs_path ON refs(path);
        CREATE INDEX refs_src ON refs(src,kind);
        CREATE INDEX refs_target ON refs(target,kind);
        CREATE TABLE ref_targets (ref_id INTEGER PRIMARY KEY, short_name TEXT NOT NULL);
        CREATE INDEX ref_targets_name ON ref_targets(short_name,ref_id);
        CREATE TABLE term_shards (term TEXT NOT NULL, shard INTEGER NOT NULL,
                                  PRIMARY KEY(term,shard));
        CREATE INDEX term_shards_shard ON term_shards(shard);
        CREATE TABLE edges (
            id TEXT PRIMARY KEY, src TEXT NOT NULL, dst TEXT NOT NULL, kind TEXT NOT NULL,
            path TEXT, line INTEGER NOT NULL, evidence TEXT NOT NULL,
            confidence TEXT NOT NULL, extractor TEXT NOT NULL, metadata TEXT NOT NULL
        );
        CREATE INDEX edges_src ON edges(src, kind);
        CREATE INDEX edges_dst ON edges(dst, kind);
        CREATE INDEX edges_path ON edges(path);
        CREATE TABLE unresolved (
            ref_id INTEGER PRIMARY KEY, reason TEXT NOT NULL, candidates INTEGER NOT NULL
        );
    """)


def create_shard(db: sqlite3.Connection) -> None:
    db.executescript("""
        CREATE TABLE chunks (
            id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, path TEXT NOT NULL,
            start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, text TEXT NOT NULL,
            search_text TEXT NOT NULL
        );
        CREATE INDEX chunks_path ON chunks(path);
        CREATE VIRTUAL TABLE chunks_fts USING fts5(
            search_text, content='chunks', content_rowid='id', tokenize='unicode61'
        );
        CREATE TRIGGER chunks_ai AFTER INSERT ON chunks BEGIN
            INSERT INTO chunks_fts(rowid,search_text) VALUES(new.id,new.search_text);
        END;
        CREATE TRIGGER chunks_ad AFTER DELETE ON chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts,rowid,search_text)
                VALUES('delete',old.id,old.search_text);
        END;
    """)
