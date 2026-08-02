import os
import sqlite3
import re
import math
from typing import List, Dict, Any, Optional

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "rag_index.db"))
TRANSCRIPTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "transcripts", "episodes"))

def parse_markdown_file(file_path: str) -> tuple[Dict[str, str], str]:
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    frontmatter = {}
    body = content
    
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            fm_text = parts[1]
            body = parts[2]
            
            for line in fm_text.splitlines():
                if ":" in line:
                    key, val = line.split(":", 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    frontmatter[key] = val
                    
    return frontmatter, body

def clean_search_query(query: str) -> str:
    # Strip non-alphanumeric characters but keep spaces for SQLite FTS5 search syntax
    cleaned = re.sub(r'[^\w\s]', ' ', query)
    # Return OR-separated terms
    words = [w.strip() for w in cleaned.split() if w.strip()]
    if not words:
        return ""
    # Join with OR for flexible matching
    return " OR ".join(words)

def chunk_transcript(body: str) -> List[Dict[str, Any]]:
    # Split text into turns
    # Turns start with e.g. "Ada Chen Rekhi (00:00:00):" or just "(00:01:21):"
    pattern = r"([\w\s\-\.\'\’]+)?\s*\((\d{1,2}:\d{2}:\d{2}|\d{1,2}:\d{2})\)\s*:"
    lines = body.splitlines()
    
    turns = []
    current_speaker = "Lenny"  # Default speaker if none detected
    current_text = []
    
    for line in lines:
        line_str = line.strip()
        if not line_str:
            continue
            
        match = re.match(pattern, line_str)
        if match:
            # If we had a previous turn, save it
            if current_text:
                turns.append({
                    "speaker": current_speaker,
                    "text": " ".join(current_text)
                })
                current_text = []
            
            speaker_part = match.group(1)
            if speaker_part:
                current_speaker = speaker_part.strip()
            # The remaining text after the timestamp colon
            remaining = line_str[match.end():].strip()
            if remaining:
                current_text.append(remaining)
        else:
            current_text.append(line_str)
            
    # Save the last turn
    if current_text:
        turns.append({
            "speaker": current_speaker,
            "text": " ".join(current_text)
        })
        
    # Group turns into sliding-window chunks
    chunks = []
    window_turns = []
    current_length = 0
    target_length = 1000  # Target characters per chunk
    overlap_turns_count = 2  # Number of turns to overlap
    
    for turn in turns:
        window_turns.append(turn)
        current_length += len(turn["speaker"]) + len(turn["text"]) + 4
        
        if current_length >= target_length:
            # Build chunk text
            chunk_txt = "\n\n".join([f"{t['speaker']}: {t['text']}" for t in window_turns])
            speakers = list(set([t["speaker"] for t in window_turns]))
            chunks.append({
                "speakers": ", ".join(speakers),
                "text": chunk_txt
            })
            
            # Slide window
            window_turns = window_turns[-overlap_turns_count:] if len(window_turns) > overlap_turns_count else []
            current_length = sum([len(t["speaker"]) + len(t["text"]) + 4 for t in window_turns])
            
    # Add any remaining turns
    if window_turns and len(window_turns) > overlap_turns_count:
        chunk_txt = "\n\n".join([f"{t['speaker']}: {t['text']}" for t in window_turns])
        speakers = list(set([t["speaker"] for t in window_turns]))
        chunks.append({
            "speakers": ", ".join(speakers),
            "text": chunk_txt
        })
        
    return chunks

def initialize_index(force: bool = False):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check if database is already populated
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='episodes'")
    exists = cursor.fetchone()
    
    if exists and not force:
        cursor.execute("SELECT COUNT(*) FROM episodes")
        count = cursor.fetchone()[0]
        if count > 0:
            print(f"RAG Index already populated with {count} episodes. Skipping indexing.")
            conn.close()
            return
            
    print("Initializing RAG index database...")
    
    # Recreate tables
    cursor.execute("DROP TABLE IF EXISTS episodes")
    cursor.execute("DROP TABLE IF EXISTS chunks")
    cursor.execute("DROP TABLE IF EXISTS chunks_fts")
    
    cursor.execute("""
    CREATE TABLE episodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guest TEXT,
        title TEXT,
        publish_date TEXT,
        youtube_url TEXT,
        description TEXT
    )
    """)
    
    cursor.execute("""
    CREATE TABLE chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        episode_id INTEGER,
        chunk_index INTEGER,
        speakers TEXT,
        text TEXT,
        FOREIGN KEY(episode_id) REFERENCES episodes(id)
    )
    """)
    
    cursor.execute("""
    CREATE VIRTUAL TABLE chunks_fts USING fts5(
        chunk_id UNINDEXED,
        episode_title,
        guest,
        speakers,
        text
    )
    """)
    
    conn.commit()
    
    if not os.path.exists(TRANSCRIPTS_DIR):
        print(f"Transcripts directory {TRANSCRIPTS_DIR} does not exist yet. Run ingestion script first.")
        conn.close()
        return
        
    # Scan files and index
    episodes_indexed = 0
    chunks_indexed = 0
    
    for folder in os.listdir(TRANSCRIPTS_DIR):
        folder_path = os.path.join(TRANSCRIPTS_DIR, folder)
        if not os.path.isdir(folder_path):
            continue
            
        transcript_file = os.path.join(folder_path, "transcript.md")
        if not os.path.exists(transcript_file):
            continue
            
        try:
            frontmatter, body = parse_markdown_file(transcript_file)
            guest = frontmatter.get("guest", folder.replace("-", " ").title())
            title = frontmatter.get("title", f"Interview with {guest}")
            publish_date = frontmatter.get("publish_date", "")
            youtube_url = frontmatter.get("youtube_url", "")
            description = frontmatter.get("description", "")
            
            # Insert episode
            cursor.execute("""
            INSERT INTO episodes (guest, title, publish_date, youtube_url, description)
            VALUES (?, ?, ?, ?, ?)
            """, (guest, title, publish_date, youtube_url, description))
            episode_id = cursor.lastrowid
            
            # Chunk and insert chunks
            chunks = chunk_transcript(body)
            for idx, chunk in enumerate(chunks):
                cursor.execute("""
                INSERT INTO chunks (episode_id, chunk_index, speakers, text)
                VALUES (?, ?, ?, ?)
                """, (episode_id, idx, chunk["speakers"], chunk["text"]))
                chunk_id = cursor.lastrowid
                
                # Insert into FTS virtual table
                cursor.execute("""
                INSERT INTO chunks_fts (chunk_id, episode_title, guest, speakers, text)
                VALUES (?, ?, ?, ?, ?)
                """, (chunk_id, title, guest, chunk["speakers"], chunk["text"]))
                
                chunks_indexed += 1
                
            episodes_indexed += 1
            if episodes_indexed % 50 == 0:
                print(f"Indexed {episodes_indexed} episodes...")
                
        except Exception as e:
            print(f"Error indexing {folder}: {e}")
            
    conn.commit()
    conn.close()
    print(f"RAG Indexing complete. Indexed {episodes_indexed} episodes, {chunks_indexed} chunks.")

def search_transcripts(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    if not os.path.exists(DB_PATH):
        return []
        
    cleaned = clean_search_query(query)
    if not cleaned:
        return []
        
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        # Use FTS5 BM25 search
        cursor.execute("""
        SELECT chunk_id, episode_title, guest, speakers, text, rank 
        FROM chunks_fts 
        WHERE chunks_fts MATCH ? 
        ORDER BY rank 
        LIMIT ?
        """, (cleaned, limit))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                "chunk_id": row["chunk_id"],
                "episode_title": row["episode_title"],
                "guest": row["guest"],
                "speakers": row["speakers"],
                "text": row["text"],
                "score": -row["rank"]  # FTS5 rank is lower for better match, negate it so higher is better
            })
        return results
    except Exception as e:
        print(f"Search error: {e}")
        # Return fallback keyword search using LIKE if FTS fails or has query errors
        cursor.execute("""
        SELECT c.id as chunk_id, e.title as episode_title, e.guest, c.speakers, c.text
        FROM chunks c
        JOIN episodes e ON c.episode_id = e.id
        WHERE c.text LIKE ?
        LIMIT ?
        """, (f"%{query}%", limit))
        results = []
        for row in cursor.fetchall():
            results.append({
                "chunk_id": row["chunk_id"],
                "episode_title": row["episode_title"],
                "guest": row["guest"],
                "speakers": row["speakers"],
                "text": row["text"],
                "score": 1.0
            })
        return results
    finally:
        conn.close()

# For semantic search / re-ranking
def cosine_similarity(v1, v2):
    dot_product = sum(x * y for x, y in zip(v1, v2))
    norm_a = math.sqrt(sum(x * x for x in v1))
    norm_b = math.sqrt(sum(y * y for y in v2))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot_product / (norm_a * norm_b)
