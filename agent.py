"""Sanyogeeta BuildStructure daily post agent: writes a post and publishes it through Buffer."""
import datetime
import json
import os
import pathlib
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

# ---- Website sanyogeetabuild.in se li gayi jaankari ----
PHONE = "+91 99344 14479"
EMAIL = "info@sanyogeetabuild.in"
WEBSITE = "https://sanyogeetabuild.in"

CONTACT = f"\n\n📞 Call/WhatsApp: {PHONE}\n📧 {EMAIL}\n🌐 {WEBSITE}"

# Sewaen aur jagah (website ke hisaab se). Naya naam jodna ho to isi list mein likhiye.
TOPICS = [
    "Civil Construction", "Pre-Engineered Building PEB", "Interior Design and Execution",
    "PEB Warehouse", "PEB Factory Shed", "Cold Storage Building", "Residential Construction",
    "Commercial Building Construction", "Industrial Construction", "Hotel and Restaurant Interior",
    "Construction Company in Bihar", "Construction in Patna", "Construction in Gurugram",
    "Construction in Delhi NCR", "Construction in Noida", "Construction in Haryana",
    "Construction in Uttar Pradesh", "Construction in Chhattisgarh", "Construction in Madhya Pradesh",
    "Site Survey and Feasibility", "Drawings and Approvals", "Project Handover",
]

SERVICES = [
    "🏗️ Civil construction: ghar, factory, office, hotel, school aur warehouse.",
    "🏭 PEB: warehouse, factory aur cold storage ke liye tez steel building.",
    "🛋️ Interior design aur execution: ek hi team, naksha se finishing tak.",
    "📐 Plot, location aur timeline bataiye, hamari team site visit aur estimate ke liye sampark karegi.",
]

# AI ko sirf yahi tathya diye jaate hain (website se)
FACTS = ("Sanyogeeta Buildstructure Pvt. Ltd. (SBPL), established 2017, head office in Gurugram, Haryana. "
         "Services: civil construction, pre-engineered buildings (PEB), interior design and execution. "
         "Sectors: residential, industrial, commercial, institutional, hospitality. "
         "Works in Delhi NCR, Haryana, Uttar Pradesh, Bihar (including Patna), Chhattisgarh, Madhya Pradesh "
         "and across India. Project stages: site assessment, design and approvals, execution, handover.")

ROOT = pathlib.Path(__file__).parent
TODAY = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).date()
DRY_RUN = os.getenv("DRY_RUN") == "true"


def post_json(url, body, headers, timeout=90):
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "sanyogeeta-agent", **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def hashtag(word):
    return "#" + "".join(c for c in str(word) if unicodedata.category(c)[0] in "LMN")


def write_content(topic):
    content = {"title": f"{topic} | Sanyogeeta BuildStructure",
               "description": f"{topic} ke liye Sanyogeeta BuildStructure se sampark kijiye.",
               "hashtags": [topic, "Construction", "PEB"]}
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return content
    prompt = (f"You write social posts for a construction company. Facts you may use: {FACTS} "
              f"Topic: {topic}. Date: {TODAY}. Return JSON with keys title (under 70 characters), "
              "description (2-3 short Hinglish lines in Roman script with 1-2 emojis) and hashtags "
              "(array of 4 relevant hashtags). "
              "No prices, discounts, ratings, guarantees, project counts, awards, certifications, "
              "phone numbers or links. Do not invent facts or claim specific completed projects.")
    # Gemini kabhi dheema hota hai: chhota timeout, dobara koshish, phir doosra model
    models = [os.getenv("GEMINI_MODEL") or "gemini-flash-latest", "gemini-flash-lite-latest"]
    for model in models:
        for attempt in (1, 2):
            try:
                data = post_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json"}},
                    {"x-goog-api-key": key}, timeout=40)
                result = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
                content.update({k: result[k] for k in content if result.get(k)})
                return content
            except Exception as error:
                print(f"AI content failed ({model}, try {attempt}):", error)
    print("AI content failed everywhere, using backup")
    return content


def pick_photo():
    # photos folder ke andar ya repository mein seedhe daali gayi files, dono chalti hain
    files = sorted(f for directory in (ROOT / "photos", ROOT) for f in directory.glob("*")
                   if f.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not files:
        return None, None
    chosen = files[TODAY.toordinal() % len(files)]
    repo, sha = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_SHA")
    path = urllib.parse.quote(chosen.relative_to(ROOT).as_posix())
    return f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/{path}", chosen.stem


def make_post(name):
    # file ka naam hi topic hai; camera jaise naam (IMG_1234) par upar wali list chalegi
    if not name or re.match(r"(?i)(img|dsc|vid|pxl|mov|whatsapp|screenshot|[0-9])", name):
        name = TOPICS[TODAY.toordinal() % len(TOPICS)]
    else:
        # "Civil Construction12" ya "Bed-room-interior" jaise naam saaf karo
        name = re.sub(r"[\s_\-]*\(?\d+\)?$", "", name.replace("-", " ").replace("_", " ")).strip() \
            or TOPICS[TODAY.toordinal() % len(TOPICS)]
    content = write_content(name)
    # Instagram ek post mein 5 se zyada hashtag nahi leta
    tags = list(dict.fromkeys(["#SanyogeetaBuild"] + [hashtag(t) for t in content["hashtags"]]))
    tags = [t for t in tags if len(t) > 1][:5]
    text = (f"{content['title']}\n\n{content['description']}\n{SERVICES[TODAY.toordinal() % len(SERVICES)]}"
            f"{CONTACT}\n{' '.join(tags)}")
    return text


def buffer(query, variables=None):
    data = post_json("https://api.buffer.com", {"query": query, "variables": variables or {}},
                     {"Authorization": "Bearer " + os.environ["BUFFER_API_KEY"]})
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]


def main():
    photo, photo_name = pick_photo()
    text = make_post(photo_name)
    print(text, "\nPhoto:", photo)
    if DRY_RUN:
        return
    if not photo:
        print("Photo nahi mili, post nahi hui. photos folder mein photo daaliye.")
        sys.exit(1)
    failed = []
    for org in buffer("query { account { organizations { id } } }")["account"]["organizations"]:
        channels = buffer("query($id: OrganizationId!) { channels(input: {organizationId: $id}) { id service } }",
                          {"id": org["id"]})["channels"]
        for channel in channels:
            service = channel["service"]
            if service == "facebook":
                meta = {"facebook": {"type": "post"}}
            elif service == "instagram":
                meta = {"instagram": {"type": "post", "shouldShareToFeed": True}}
            else:
                continue
            payload = {"channelId": channel["id"], "text": text, "schedulingType": "automatic",
                       "mode": "shareNow", "assets": [{"image": {"url": photo}}], "metadata": meta}
            try:
                result = buffer(
                    "mutation($input: CreatePostInput!) { createPost(input: $input) { "
                    "... on PostActionSuccess { post { id } } ... on MutationError { message } } }",
                    {"input": payload})["createPost"]
                if "post" not in result:
                    raise RuntimeError(result.get("message"))
                print(service, "OK")
            except Exception as error:
                print(service, "FAILED:", error)
                failed.append(service)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
