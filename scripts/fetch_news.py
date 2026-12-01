"""
Dış Basın — haber toplayıcı.

Her çalıştığında (GitHub Actions ile 12 saatte bir):
  1. Aşağıdaki kaynakların RSS akışlarını okur
  2. Son 24 saatin haberlerini alır, aynı haberin tekrarlarını birleştirir
  3. Türkiye ile ilgili olanları "Türkiye" bölümüne taşır
  4. Her bölümde yalnızca en önemli birkaç haberi tutar (bombardıman yok)
  5. Başlık ve kısa özeti Türkçeye çevirir
  6. data/news.json dosyasına yazar

Haber sayısını değiştirmek için LIMITS sözlüğüne bakın.
"""

import html
import json
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote_plus

import feedparser

# ---------------------------------------------------------------------------
# AYARLAR
# ---------------------------------------------------------------------------

# Her güncellemede bölüm başına gösterilecek en fazla haber sayısı
LIMITS = {"turkiye": 10, "ekonomi": 6, "siyaset": 6, "teknoloji": 6}

# Kaç saatten eski haberler alınmasın
MAX_AGE_HOURS = 24

# Tek bir kaynaktan bir bölüme en fazla kaç haber girebilsin (çeşitlilik için)
MAX_PER_SOURCE_PER_SECTION = 2

CATEGORY_NAMES = {
    "turkiye": "Türkiye",
    "ekonomi": "Ekonomi",
    "siyaset": "Siyaset",
    "teknoloji": "Teknoloji",
}


def gnews(query: str) -> str:
    """Google News arama akışı (RSS vermeyen siteler için)."""
    return (
        "https://news.google.com/rss/search?q="
        + quote_plus(query + " when:1d")
        + "&hl=en-US&gl=US&ceid=US:en"
    )


# (Kaynak adı, RSS adresi, bölüm, önem puanı 1-3)
FEEDS = [
    # --- Türkiye hakkında yabancı basın ---
    ("Google News", gnews('Turkey OR Türkiye OR Erdogan OR "Turkish lira"'), "turkiye", 2),
    ("Reuters", gnews("site:reuters.com Turkey OR Türkiye"), "turkiye", 3),
    ("AP", gnews("site:apnews.com Turkey OR Türkiye"), "turkiye", 3),
    ("Bloomberg", gnews("site:bloomberg.com Turkey OR Türkiye"), "turkiye", 3),
    ("The Guardian", "https://www.theguardian.com/world/turkey/rss", "turkiye", 2),
    ("Al-Monitor", gnews("site:al-monitor.com Turkey OR Türkiye"), "turkiye", 2),
    # --- Ekonomi ---
    ("Financial Times", "https://www.ft.com/world?format=rss", "ekonomi", 3),
    ("The Economist", "https://www.economist.com/finance-and-economics/rss.xml", "ekonomi", 3),
    ("Bloomberg", "https://feeds.bloomberg.com/markets/news.rss", "ekonomi", 3),
    ("Reuters", gnews("site:reuters.com economy OR markets"), "ekonomi", 3),
    ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "ekonomi", 2),
    # --- Siyaset / dünya ---
    ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml", "siyaset", 3),
    ("New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml", "siyaset", 3),
    ("AP", gnews("site:apnews.com world politics"), "siyaset", 3),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", "siyaset", 2),
    ("DW", "https://rss.dw.com/rdf/rss-en-world", "siyaset", 2),
    ("France 24", "https://www.france24.com/en/rss", "siyaset", 2),
    ("Euronews", "https://www.euronews.com/rss?format=mrss&level=theme&name=news", "siyaset", 2),
    ("Politico Europe", "https://www.politico.eu/feed/", "siyaset", 2),
    ("Foreign Policy", "https://foreignpolicy.com/feed/", "siyaset", 2),
    # --- Teknoloji ---
    ("The Verge", "https://www.theverge.com/rss/index.xml", "teknoloji", 2),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "teknoloji", 2),
    ("TechCrunch", "https://techcrunch.com/feed/", "teknoloji", 2),
    ("Wired", "https://www.wired.com/feed/rss", "teknoloji", 2),
]

# Türkiye ile ilgili haberleri yakalayan kelimeler (büyük/küçük harf duyarlı olanlar ayrı)
TURKEY_PATTERNS_CS = [r"\bTurkey\b", r"\bTURKEY\b"]  # "turkey" (hindi) karışmasın
TURKEY_PATTERNS_CI = [
    r"\bT[üu]rkiye\b", r"\bTurkish\b", r"\bTurks\b", r"\bErdo[gğ]an\b", r"\bAnkara\b",
    r"\b[Iİ]stanbul\b", r"\bIzmir\b", r"\bİzmir\b", r"\blira\b", r"\bCHP\b",
    r"\bİmamo[gğ]lu\b", r"\bImamo[gğ]lu\b", r"\bFidan\b", r"\bŞimşek\b", r"\bSimsek\b",
]
TURKEY_EXCLUDE = re.compile(r"thanksgiving|roast turkey|turkey recipe|wild turkey", re.I)

USER_AGENT = "Mozilla/5.0 (DisBasin news reader; +https://github.com)"


# ---------------------------------------------------------------------------
# YARDIMCILAR
# ---------------------------------------------------------------------------

def clean_text(raw: str, limit: int = 280) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return text


def is_about_turkey(text: str) -> bool:
    if TURKEY_EXCLUDE.search(text):
        return False
    if any(re.search(p, text) for p in TURKEY_PATTERNS_CS):
        return True
    return any(re.search(p, text, re.I) for p in TURKEY_PATTERNS_CI)


def entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(time.mktime(t), tz=timezone.utc)
    return None


def norm_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"[^a-z0-9ğüşöçıİ ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def split_gnews_title(title: str, fallback_source: str) -> tuple[str, str]:
    """Google News başlıkları 'Başlık - Kaynak' biçimindedir."""
    if " - " in title:
        head, src = title.rsplit(" - ", 1)
        if 0 < len(src) <= 40:
            return head.strip(), src.strip()
    return title, fallback_source


# ---------------------------------------------------------------------------
# TOPLAMA
# ---------------------------------------------------------------------------

def collect(feeds=FEEDS, now=None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=MAX_AGE_HOURS)
    items = []
    for source, url, category, weight in feeds:
        try:
            parsed = feedparser.parse(url, agent=USER_AGENT)
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {source}: {exc}", file=sys.stderr)
            continue
        count = 0
        for e in parsed.entries[:40]:
            title = clean_text(e.get("title", ""), 200)
            link = e.get("link", "")
            if not title or not link:
                continue
            src = source
            if "news.google.com" in url:
                title, src = split_gnews_title(title, source)
                summary = ""  # Google özetleri yalnızca başlığı tekrarlar
            else:
                summary = clean_text(e.get("summary", "") or e.get("description", ""))
            published = entry_time(e)
            if published and published < cutoff:
                continue
            items.append({
                "title": title,
                "summary": summary,
                "link": link,
                "source": src,
                "feed_category": category,
                "weight": weight,
                "published": (published or now).isoformat(),
            })
            count += 1
        print(f"  {source:16} [{category}] {count} haber")
    return items


def dedupe(items: list[dict]) -> list[dict]:
    """Benzer başlıkları tek habere indirir; kaç kaynakta geçtiğini sayar."""
    groups: list[dict] = []
    for it in sorted(items, key=lambda x: -x["weight"]):
        n = norm_title(it["title"])
        for g in groups:
            if SequenceMatcher(None, n, g["_norm"]).ratio() > 0.72:
                g["_sources"].add(it["source"])
                if not g["summary"] and it["summary"]:
                    g["summary"] = it["summary"]
                break
        else:
            it = dict(it, _norm=n, _sources={it["source"]})
            groups.append(it)
    return groups


def score(it: dict, now: datetime) -> float:
    age_h = (now - datetime.fromisoformat(it["published"])).total_seconds() / 3600
    freshness = max(0.0, 1 - age_h / MAX_AGE_HOURS)          # 0..1
    coverage = min(len(it["_sources"]), 4) - 1               # 0..3 (çok kaynakta geçiyorsa önemli)
    return it["weight"] * 1.0 + coverage * 1.5 + freshness * 1.5


def select(items: list[dict], now=None) -> dict[str, list[dict]]:
    now = now or datetime.now(timezone.utc)
    for it in items:
        text = f"{it['title']} {it['summary']}"
        it["category"] = "turkiye" if (it["feed_category"] == "turkiye" or is_about_turkey(text)) else it["feed_category"]
        it["score"] = score(it, now)

    sections: dict[str, list[dict]] = {}
    for cat, limit in LIMITS.items():
        pool = sorted((i for i in items if i["category"] == cat), key=lambda x: -x["score"])
        chosen, per_source = [], {}
        for it in pool:
            if per_source.get(it["source"], 0) >= MAX_PER_SOURCE_PER_SECTION:
                continue
            per_source[it["source"]] = per_source.get(it["source"], 0) + 1
            chosen.append(it)
            if len(chosen) >= limit:
                break
        sections[cat] = chosen
    return sections


# ---------------------------------------------------------------------------
# ÇEVİRİ
# ---------------------------------------------------------------------------

def translate_all(sections: dict[str, list[dict]]) -> None:
    try:
        from deep_translator import GoogleTranslator
        tr = GoogleTranslator(source="auto", target="tr")
    except Exception as exc:  # noqa: BLE001
        print(f"Çeviri kullanılamıyor: {exc}", file=sys.stderr)
        tr = None

    def t(text: str) -> str:
        if not text or tr is None:
            return text
        for attempt in range(3):
            try:
                return tr.translate(text) or text
            except Exception:  # noqa: BLE001
                time.sleep(1.5 * (attempt + 1))
        return text

    for items in sections.values():
        for it in items:
            it["title_tr"] = t(it["title"])
            it["summary_tr"] = t(it["summary"])
            time.sleep(0.3)


# ---------------------------------------------------------------------------
# ÇIKTI
# ---------------------------------------------------------------------------

def build_output(sections, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    out = {"updated": now.isoformat(), "sections": []}
    for cat, items in sections.items():
        out["sections"].append({
            "id": cat,
            "name": CATEGORY_NAMES[cat],
            "items": [{
                "title": it.get("title_tr") or it["title"],
                "title_original": it["title"],
                "summary": it.get("summary_tr") or it["summary"],
                "source": it["source"],
                "also_in": sorted(s for s in it["_sources"] if s != it["source"]),
                "link": it["link"],
                "published": it["published"],
            } for it in items],
        })
    return out


def main(out_path: str = "data/news.json", translate: bool = True) -> None:
    now = datetime.now(timezone.utc)
    print("Kaynaklar okunuyor…")
    items = dedupe(collect(now=now))
    sections = select(items, now)
    if translate:
        print("Türkçeye çevriliyor…")
        translate_all(sections)
    out = build_output(sections, now)
    total = sum(len(s["items"]) for s in out["sections"])
    if total == 0 and Path(out_path).exists():
        print("Hiç haber alınamadı; eski liste korunuyor.", file=sys.stderr)
        return
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Tamam: {total} haber → {out_path}")


if __name__ == "__main__":
    main(*(sys.argv[1:2] or []))
