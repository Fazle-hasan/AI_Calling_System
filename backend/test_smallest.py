import httpx

api_key = "sk_14c50ef8b4e14419eac8c75cac733cdd"
url = "https://api.smallest.ai/waves/v1/tts"

payloads = [
    {
        "text": "Hello, this is a test.",
        "voice_id": "radhika",
        "model": "lightning_v3.1_pro",
        "sample_rate": 24000,
        "output_format": "wav"
    },
    {
        "text": "Hello, this is a test.",
        "voice_id": "radhika",
        "model": "lightning",
        "sample_rate": 24000,
    }
]

headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json",
    "Accept": "audio/wav",
}

for i, payload in enumerate(payloads):
    print(f"\n--- Testing Payload {i+1} ---")
    print(payload)
    resp = httpx.post(url, json=payload, headers=headers)
    print("Status:", resp.status_code)
    try:
        print("Body:", resp.json())
    except:
        print("Body (text):", resp.text)
