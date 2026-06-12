import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv('.env')
url = os.environ.get('SUPABASE_URL')
key = os.environ.get('SUPABASE_SERVICE_ROLE_KEY')
supabase = create_client(url, key)

calls = supabase.table('calls').select('id, candidate_id, recording_url').order('created_at', desc=True).limit(5).execute()
if calls.data:
    for c in calls.data:
        if c.get('recording_url'):
            print(f"Call ID: {c['id']}")
            print(f"Recording URL: {c['recording_url']}")
            break
    else:
        print('No recordings found in the last 5 calls.')
else:
    print('No calls found')
