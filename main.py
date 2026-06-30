import os
import discord
from discord.ext import tasks
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta

# ==========================
# 設定
# ==========================

DQX_SCHEDULE_URL = "https://hiroba.dqx.jp/sc/tokoyami/"

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
CHANNEL_ID = int(os.getenv("CHANNEL_ID", "0"))

JST_OFFSET = 9  # UTC+9


# ==========================
# 時刻関連
# ==========================

def get_jst_now():
    return datetime.utcnow() + timedelta(hours=JST_OFFSET)


def parse_time_range(time_range: str):
    """
    "6:00 ～ 6:59" → (6, 0)
    """
    try:
        start, _ = time_range.split("～")
        hour, minute = start.strip().split(":")
        return int(hour), int(minute)
    except:
        return None, None


# ==========================
# スケジュール取得
# ==========================

def fetch_all_army_times():
    """
    全兵団の時間帯だけ抽出して返す
    """
    html = requests.get(DQX_SCHEDULE_URL).text
    soup = BeautifulSoup(html, "html.parser")

    result = []

    tables = soup.find_all("table")
    if not tables:
        return result

    table = tables[0]
    rows = table.find_all("tr")

    for row in rows:
        cols = row.find_all("td")
        if not cols:
            continue

        time_range = cols[0].get_text(strip=True)

        for i, col in enumerate(cols[1:], start=1):
            text = col.get_text(strip=True)
            if "全兵団" in text:
                result.append({
                    "day_index": i,
                    "time_range": time_range
                })

    return result


# ==========================
# 次の全兵団の開始時刻を計算
# ==========================

def get_next_all_army_start():
    now = get_jst_now()
    schedule = fetch_all_army_times()

    # 今日の列だけ抽出（day_index=1）
    today = [item for item in schedule if item["day_index"] == 1]

    candidates = []

    for item in today:
        hour, minute = parse_time_range(item["time_range"])
        if hour is None:
            continue

        start_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

        if start_time > now:
            candidates.append(start_time)

    if not candidates:
        return None

    return min(candidates)


# ==========================
# Discord Bot
# ==========================

intents = discord.Intents.default()
client = discord.Client(intents=intents)

already_notified = False


@client.event
async def on_ready():
    print(f"Logged in as {client.user}")
    check_defense.start()


@tasks.loop(minutes=1)
async def check_defense():
    global already_notified

    channel = client.get_channel(CHANNEL_ID)
    if channel is None:
        print("CHANNEL_ID が正しくありません")
        return

    now = get_jst_now()
    next_start = get_next_all_army_start()

    if next_start is None:
        return

    notify_time = next_start - timedelta(minutes=10)

    # 10分前になった瞬間に通知
    if notify_time <= now < notify_time + timedelta(minutes=1):
        if not already_notified:
            await channel.send(
                f"【防衛軍】『全兵団』が {next_start.strftime('%H:%M')} に開始します！（10分前通知）"
            )
            already_notified = True

    # 時間が過ぎたらリセット
    if now > next_start:
        already_notified = False


# ==========================
# エントリポイント
# ==========================

if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
