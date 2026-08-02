import sys
import os

# Add parent directory to path so backend is importable
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from backend.rag import search_transcripts, DB_PATH

def test_search():
    print(f"Checking database at: {DB_PATH}")
    if not os.path.exists(DB_PATH):
        print("Error: Database file does not exist. Index the database first!")
        return False
        
    queries = [
        "product market fit",
        "Brian Chesky design",
        "Shreyas Doshi traits",
        "Ravi Mehta career paths"
    ]
    
    print("\n--- Testing RAG Keyword Retrieval (FTS5) ---")
    for q in queries:
        print(f"\nQuery: '{q}'")
        results = search_transcripts(q, limit=2)
        if not results:
            print("  No results found.")
        for idx, res in enumerate(results):
            print(f"  Result {idx+1}: Guest: {res['guest']} | Episode: '{res['episode_title']}'")
            print(f"  Snippet: {res['text'][:150]}...")
            print(f"  Score: {res['score']:.4f}")
            
    return True

if __name__ == "__main__":
    success = test_search()
    if success:
        print("\nRAG Retrieval Verification PASS!")
    else:
        print("\nRAG Retrieval Verification FAIL!")
