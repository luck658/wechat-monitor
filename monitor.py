"""
公众号监控 — 每日抓取最新文章 → Obsidian + 飞书通知
只收录 SINCE 日期之后的内容，旧文自动过滤。
"""
import requests
import re
import urllib.parse
import os
import json
import time
from datetime import datetime

# ═══════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════

ACCOUNTS = [
    ("数字生命卡兹克", "数字生命卡兹克"),
    ("李继刚 AI", "李继刚"),
    ("饼干哥哥AGI", "饼干哥哥AGI"),
    ("洛小山 AI", "洛小山"),
    ("AI寒武纪", "AI寒武纪"),
    ("甲子光年", "甲子光年"),
    ("云中江树 AI", "云中江树"),
    ("AI前线", "AI前线"),
]

OUTPUT_DIR = r"C:\Users\LKlkl\Documents\Obsidian Vault\公众号监控"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CHECKPOINT_FILE = os.path.join(SCRIPT_DIR, "seen.json")
DELAY = 8
SINCE = "2026-06-07"

# 飞书 Webhook（填你的地址后启用）
FEISHU_WEBHOOK = ""  # https://open.feishu.cn/open-apis/bot/v2/hook/xxx


# ═══════════════════════════════════════════
# 解析
# ═══════════════════════════════════════════

def clean_html(text):
    text = re.sub(r'<[^>]+>', '', text).strip()
    text = text.replace('&ldquo;', '"').replace('&rdquo;', '"')
    text = text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
    return text


def parse_article(item_html):
    title_match = re.search(r'<h3[^>]*>\s*<a[^>]*>(.*?)</a>', item_html, re.DOTALL)
    if not title_match:
        return None
    title = clean_html(title_match.group(1))

    link_match = re.search(r'href="(/link\?url=[^"]+)"', item_html)
    if not link_match:
        return None

    summary = ""
    sm = re.search(r'<p[^>]*class="[^"]*txt-info[^"]*"[^>]*>(.*?)</p>', item_html, re.DOTALL)
    if sm:
        summary = clean_html(sm.group(1))

    ts = 0
    ts_match = re.search(r"timeConvert\('(\d+)'\)", item_html)
    if ts_match:
        try:
            ts = int(ts_match.group(1))
        except:
            pass

    date_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else ""
    return {
        'title': title,
        'summary': summary,
        'date': date_str,
        'ts': ts,
        'id': "https://weixin.sogou.com" + link_match.group(1),
    }


def fetch_recent(session, query):
    """抓取首页全部文章，只返回 SINCE 之后最新的那篇"""
    url = f"https://weixin.sogou.com/weixin?type=2&query={urllib.parse.quote(query)}&ie=utf8"
    r = session.get(url, timeout=15)

    if '验证码' in r.text:
        return None

    ul_match = re.search(r'<ul\s+class="news-list">(.*?)</ul>', r.text, re.DOTALL)
    if not ul_match:
        return None

    items = re.findall(r'<li[^>]*>(.*?)</li>', ul_match.group(1), re.DOTALL)
    if not items:
        return None

    articles = []
    for item_html in items:
        article = parse_article(item_html)
        if article:
            articles.append(article)

    if not articles:
        return None

    recent = [a for a in articles if a['date'] >= SINCE]
    if not recent:
        return None

    recent.sort(key=lambda a: a['ts'], reverse=True)
    best = recent[0]
    del best['ts']
    return best


# ═══════════════════════════════════════════
# 飞书通知
# ═══════════════════════════════════════════

def notify_feishu(new_articles, today):
    """推送新文章到飞书群"""
    if not FEISHU_WEBHOOK or not new_articles:
        return

    lines = [f"📰 公众号监控 · {today}", ""]
    for name, article in new_articles:
        lines.append(f"**{name}**")
        lines.append(f"[{article['title']}]({article['id']})")
        lines.append(f"📅 {article['date']}")
        lines.append("")
    lines.append(f"共 {len(new_articles)} 篇新文章")

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"📰 公众号监控 · {today}"},
                "template": "blue"
            },
            "elements": [
                {
                    "tag": "markdown",
                    "content": "\n".join(lines)
                }
            ]
        }
    }

    try:
        r = requests.post(FEISHU_WEBHOOK, json=payload, timeout=10)
        if r.status_code == 200 and r.json().get("code") == 0:
            print("  📤 飞书通知已发送")
        else:
            print(f"  ⚠️ 飞书通知失败: {r.status_code} {r.text[:100]}")
    except Exception as e:
        print(f"  ⚠️ 飞书通知异常: {e}")


# ═══════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════

def main():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })

    seen = set()
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, 'r', encoding='utf-8') as f:
            seen = set(json.load(f))

    today = datetime.now().strftime("%Y-%m-%d")
    daily_file = os.path.join(OUTPUT_DIR, f"{today}.md")
    new_articles = []

    for query, name in ACCOUNTS:
        article = fetch_recent(session, query)

        if article and article['id'] not in seen:
            seen.add(article['id'])
            new_articles.append((name, article))
            print(f"  ✅ {name}: {article['date']} — {article['title'][:40]}...")

        elif article:
            print(f"  ⏭️ {name}: 已收录过")

        else:
            print(f"  —  {name}: 无 {SINCE} 之后的新文章")

        time.sleep(DELAY)

    # 写 Obsidian
    content = f"---\ntags: [公众号监控]\ndate: {today}\n---\n\n# 📰 {today}\n\n"

    if new_articles:
        for name, article in new_articles:
            content += f"## {name}\n\n"
            content += f"### [{article['title']}]({article['id']})\n\n"
            if article['summary']:
                content += f"> {article['summary']}\n\n"
            if article['date']:
                content += f"📅 {article['date']}\n\n"
            content += "---\n\n"
    else:
        content += "今日无新文章。\n\n"

    content += f"\n> 今日新增 {len(new_articles)} 篇，累计收录 {len(seen)} 篇"

    with open(daily_file, 'w', encoding='utf-8') as f:
        f.write(content)

    with open(CHECKPOINT_FILE, 'w', encoding='utf-8') as f:
        json.dump(list(seen), f)

    print(f"\n✅ {today}: +{len(new_articles)} 篇 → {daily_file}")

    # 飞书通知
    if new_articles:
        notify_feishu(new_articles, today)

    return new_articles


if __name__ == '__main__':
    main()
