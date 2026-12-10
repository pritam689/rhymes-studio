import os, json, sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
if not all(os.environ.get(k) for k in need):
    print("YouTube login not set yet - skipping upload (video is saved as a download)."); sys.exit(0)

meta = json.load(open("out/meta.json"))
_s = os.environ["YT_CLIENT_SECRET"].strip().strip("'\"")
_i = os.environ["YT_CLIENT_ID"].strip().strip("'\"")
_r = os.environ["YT_REFRESH_TOKEN"].strip().strip("'\"")
print("CHECK secret: length", len(_s), "starts GOCSPX-:", _s.startswith("GOCSPX-"), "| id length", len(_i), "id ok:", _i.endswith(".apps.googleusercontent.com"), "| token length", len(_r), "starts 1//:", _r.startswith("1//"), flush=True)
creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"].strip().strip("'\""),
                    client_id=os.environ["YT_CLIENT_ID"].strip().strip("'\""), client_secret=os.environ["YT_CLIENT_SECRET"].strip().strip("'\""),
                    token_uri="https://oauth2.googleapis.com/token")
creds.refresh(Request())
yt = build("youtube", "v3", credentials=creds)

mine = yt.channels().list(part="snippet", mine=True).execute()["items"][0]
expected = os.environ.get("EXPECT_CHANNEL_ID", "UCCm3iV4vxbWPW2-iJA8-66Q")
if mine["id"] != expected:
    sys.exit(f"STOP: login belongs to channel {mine['id']}, not the Rhymes channel. Nothing uploaded.")

body = {"snippet": {"title": meta["title"], "description": meta["description"][:4500],
                    "tags": meta["tags"][:15], "categoryId": "24"},
        "status": {"privacyStatus": os.environ.get("PRIVACY", "public"),
                   "selfDeclaredMadeForKids": True}}
req = yt.videos().insert(part="snippet,status", body=body,
                         media_body=MediaFileUpload("out/episode.mp4", chunksize=-1, resumable=True))
resp = None
while resp is None:
    status, resp = req.next_chunk()
print("UPLOADED video id:", resp["id"])
json.dump({"video_id": resp["id"]}, open("out/uploaded.json", "w"))
