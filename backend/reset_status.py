import sys
from pathlib import Path

# Add backend dir to python path so we can import src
backend_dir = Path(__file__).parent.resolve()
sys.path.append(str(backend_dir))

from src import db

def reset_all_candidates():
    # Fetch all candidates
    candidates = db.supabase().table("candidates").select("id").execute().data
    print(f"Found {len(candidates)} candidates.")
    
    count = 0
    for c in candidates:
        try:
            db.update_candidate(c["id"], {"status": "new"})
            count += 1
        except Exception as e:
            print(f"Failed to update candidate {c['id']}: {e}")
            
    print(f"Successfully reset {count} candidates to 'new' status.")

if __name__ == "__main__":
    reset_all_candidates()
