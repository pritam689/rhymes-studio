import os, sys, json, re, subprocess, asyncio, time, textwrap, urllib.parse
from pathlib import Path

W, H, FPS = 1920, 1080, 25
VOICE = os.environ.get("VOICE", "en-GB-SoniaNeural")
RATE = os.environ.get("RATE", "-10%")
FAKE = os.environ.get("FAKE_SERVICES") == "1"   # local test only
OUT = Path("out"); OUT.mkdir(exist_ok=True)

def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

def load_story():
    raw = os.environ["STORY"].strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    s = json.loads(raw)
    assert s.get("title") and len(s.get("scenes", [])) >= 6, "story too short"
    return s

def make_voice(text, path):
    if FAKE:
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
             "-t", str(max(3, len(text) / 15)), str(path)])
        return
    import edge_tts
    async def go():
        await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))
    asyncio.run(go())

def fallback_card(idx, title, text, path):
    from PIL import Image, ImageDraw, ImageFont
    colours = [(255, 214, 165), (202, 255, 191), (155, 246, 255), (189, 178, 255), (255, 198, 255), (253, 255, 182)]
    img = Image.new("RGB", (1280, 720), colours[idx % len(colours)])
    d = ImageDraw.Draw(img)
    try:
        big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
    except Exception:
        big = ImageFont.load_default()
    d.text((60, 50), title, fill=(60, 40, 90), font=big)
    y = 200
    for line in textwrap.wrap(text, 38)[:7]:
        d.text((60, y), line, fill=(40, 40, 40), font=big)
        y += 70
    img.save(path)

def make_picture(idx, title, scene, path):
    if FAKE:
        fallback_card(idx, title, scene.get("picture", ""), path); return "card"
    import requests
    from PIL import Image
    prompt = ("cute colourful 3D cartoon illustration for a children's story, soft lighting, "
              "friendly characters, no text, " + scene.get("picture", ""))
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + \
          f"?width=1280&height=720&nologo=true&seed={idx + 7}"
    for attempt in range(6):
        try:
            u = url.replace(f"seed={idx + 7}", f"seed={idx + 7 + attempt * 13}")
            r = requests.get(u, timeout=120)
            print(f"picture scene {idx} try {attempt}: HTTP {r.status_code}", flush=True)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                path.write_bytes(r.content)
                Image.open(path).verify()
                time.sleep(4)
                return "ai"
        except Exception as e:
            print("picture try", attempt, e, file=sys.stderr, flush=True)
        time.sleep(15 + attempt * 10)
    fallback_card(idx, title, scene.get("picture", ""), path)
    return "card"

def make_clip(img, audio, out):
    d = duration(audio) + 0.6
    frames = int(d * FPS)
    vf = (f"scale=2400:-2,zoompan=z='min(zoom+0.0006,1.18)':d={frames}:"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-i", str(audio), "-vf", vf,
         "-af", "apad=pad_dur=0.6", "-t", f"{d:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", str(out)])

def main():
    story = load_story()
    clips, kinds = [], []
    for i, sc in enumerate(story["scenes"]):
        a, p, c = OUT / f"a{i:02d}.mp3", OUT / f"p{i:02d}.png", OUT / f"c{i:02d}.mp4"
        make_voice(sc["text"], a)
        kinds.append(make_picture(i, story["title"], sc, p))
        make_clip(p, a, c)
        clips.append(c)
        print(f"scene {i + 1}/{len(story['scenes'])} done ({kinds[-1]})", flush=True)
    lst = OUT / "list.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(OUT / "episode.mp4")])
    meta = {"title": story["title"][:95], "description": story.get("description", ""),
            "tags": story.get("tags", []), "episode_id": os.environ.get("EPISODE_ID", ""),
            "length_seconds": round(duration(OUT / "episode.mp4")), "pictures": kinds}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta))

if __name__ == "__main__":
    main()
