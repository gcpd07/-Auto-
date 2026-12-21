import os
import re
from datetime import datetime, timedelta, timezone
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import pandas as pd
import requests
from bs4 import BeautifulSoup

# ================= 設定區（從環境變數讀取） =================
LINE_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
LINE_TARGET_ID = os.environ.get(
    "LINE_TARGET_ID"
)  # 個人 User ID 或 群組 Group ID
IMGBB_API_KEY = os.environ.get("IMGBB_API_KEY")
CSV_FILE = "shine_muscat_history.csv"
CHART_FILE = "trend_chart.png"

# 設定台灣時區 (UTC+8)
TW_TZ = timezone(timedelta(hours=8))
now = datetime.now(TW_TZ)
today_str = now.strftime("%Y-%m-%d")
time_str = now.strftime("%H:%M")


# ================= 1. 取得即時匯率 (KRW -> TWD) =================
def get_krw_to_twd_rate():
    url = "https://open.er-api.com/v6/latest/KRW"
    res = requests.get(url, timeout=15).json()
    return float(res["rates"]["TWD"])


# ================= 2. 爬取 garakprice.com 價格 =================
def fetch_garak_prices():
  url = "https://www.garakprice.com/"
  headers = {
      "User-Agent": (
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
      )
  }
  res = requests.get(url, headers=headers, timeout=20)
  res.encoding = "utf-8"
  soup = BeautifulSoup(res.text, "html.parser")

  # 把整個網頁壓平成純文字，避免 HTML 巢狀 div 干擾
  full_text = " ".join(soup.get_text(" ").split())

  # 直接用正規表示式精準鎖定：
  # 포도 샤인머스캣 + (2키로 或 4키로) + ... + 특 + 緊接著的價格數字 (例如 13,257) + 日期 (例如 12/21)
  pattern_2kg = r"샤인머스캣\s*2키로상자\s*특\s*([\d,]+)\s*(\d{2}/\d{2})?"
  pattern_4kg = r"샤인머스캣\s*4키로상자\s*특\s*([\d,]+)\s*(\d{2}/\d{2})?"

  m2 = re.search(pattern_2kg, full_text)
  m4 = re.search(pattern_4kg, full_text)

  # 若網頁中間有其他字（如單位/說明），用較寬鬆但限制長度的模式做備援
  if not m2:
    m2 = re.search(
        r"샤인머스캣[^0-9]{0,20}2키로[^0-9]{0,20}특[^0-9]{0,15}(\d{1,3}(?:,\d{3})+)",
        full_text,
    )
  if not m4:
    m4 = re.search(
        r"샤인머스캣[^0-9]{0,20}4키로[^0-9]{0,20}특[^0-9]{0,15}(\d{1,3}(?:,\d{3})+)",
        full_text,
    )

  if not m2 or not m4:
    # 若還是失敗，印出網頁中含有「샤인머스캣」的片段方便除錯
    snippets = re.findall(r".{0,10}샤인머스캣.{0,50}", full_text)
    print("網頁中含 샤인머스캣 的片段：", snippets[:5])
    raise ValueError(
        f"抓取失敗：2kg={'找到' if m2 else 'None'}, 4kg={'找到' if m4 else 'None'}"
    )

  price_2kg = int(m2.group(1).replace(",", ""))
  price_4kg = int(m4.group(1).replace(",", ""))
  date_label = (
      m2.group(2)
      if (m2.lastindex and m2.lastindex >= 2 and m2.group(2))
      else now.strftime("%m/%d")
  )

  return price_2kg, price_4kg, date_label


# ================= 3. 更新歷史紀錄 CSV =================
def update_history(date_str, p2_krw, p4_krw, p2_twd, p4_twd):
    if os.path.exists(CSV_FILE):
        df = pd.read_csv(CSV_FILE)
    else:
        df = pd.DataFrame(
            columns=["date", "krw_2kg", "krw_4kg", "twd_2kg", "twd_4kg"]
        )

    # 若當天已有資料則覆蓋，否則新增
    df = df[df["date"] != date_str]
    new_row = pd.DataFrame([{
        "date": date_str,
        "krw_2kg": p2_krw,
        "krw_4kg": p4_krw,
        "twd_2kg": p2_twd,
        "twd_4kg": p4_twd,
    }])
    df = pd.concat([df, new_row], ignore_index=True)
    df = df.sort_values("date").tail(35)  # 保留最近 35 天作圖
    df.to_csv(CSV_FILE, index=False)
    return df


# ================= 4. 繪製折線圖（對齊圖二風格並優化版面） =================
def generate_chart(df):
    # 設定中文字型（適用於 Linux GitHub Actions 環境安裝 fonts-noto-cjk）
    plt.rcParams["font.sans-serif"] = [
        "Noto Sans CJK TC",
        "Microsoft JhengHei",
        "SimHei",
        "sans-serif",
    ]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=150)

    dates_short = [d[5:].replace("-", "/") for d in df["date"]]
    y2 = df["twd_2kg"].tolist()
    y4 = df["twd_4kg"].tolist()

    # 繪製兩條折線
    ax.plot(
        dates_short,
        y2,
        marker="o",
        markersize=4,
        color="#2b6cb0",
        linewidth=1.5,
        label="2kg (特級)",
    )
    ax.plot(
        dates_short,
        y4,
        marker="o",
        markersize=4,
        color="#dd6b20",
        linewidth=1.5,
        label="4kg (特級)",
    )

    # 標示最新一筆金額在右側（並預留 X 軸空間避免與圖例重疊）
    last_idx = len(dates_short) - 1
    ax.text(
        last_idx + 0.3,
        y2[-1],
        f"NT${y2[-1]}",
        va="center",
        fontsize=9,
        color="#222222",
    )
    ax.text(
        last_idx + 0.3,
        y4[-1],
        f"NT${y4[-1]}",
        va="center",
        fontsize=9,
        color="#222222",
    )

    ax.set_title(
        "麝香葡萄（特級）拍賣價格走勢（台幣）",
        loc="left",
        fontsize=13,
        pad=15,
        fontweight="bold",
    )
    ax.set_ylabel("價格（新台幣 TWD）", fontsize=10, color="#555555")
    ax.set_xlabel("拍賣日期", fontsize=10, color="#555555")

    # 網格與邊框美化
    ax.grid(axis="y", linestyle="-", alpha=0.3, color="#cccccc")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#cccccc")
    ax.spines["bottom"].set_color("#cccccc")

    # 調整 X 軸與 Y 軸範圍，防止標籤被切掉或撞到圖例
    ax.set_xlim(-0.5, len(dates_short) + 2.5)
    y_min = min(min(y2), min(y4)) - 30
    y_max = max(max(y2), max(y4)) + 60
    ax.set_ylim(max(0, y_min), y_max)

    # 稀疏化 X 軸日期刻度（約顯示 4~5 個日期）
    step = max(1, len(dates_short) // 4)
    ax.set_xticks(range(0, len(dates_short), step))
    ax.set_xticklabels(
        [dates_short[i] for i in range(0, len(dates_short), step)],
        fontsize=8,
        color="#666666",
    )
    ax.tick_params(axis="y", labelsize=8, colors="#666666")

    # 右上角圖例
    ax.legend(title="規格", loc="upper right", frameon=True, fontsize=8)

    plt.tight_layout()
    plt.savefig(CHART_FILE)
    plt.close()


# ================= 5. 上傳圖片至 ImgBB 取得公開 URL =================
def upload_image(image_path):
    with open(image_path, "rb") as file:
        url = "https://api.imgbb.com/1/upload"
        payload = {"key": IMGBB_API_KEY}
        files = {"image": file}
        res = requests.post(url, data=payload, files=files, timeout=30).json()
        return res["data"]["url"]


# ================= 6. 推播至 LINE =================
def push_to_line(text_msg, image_url):
    url = "https://api.line.me/v2/bot/message/push"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_TOKEN}",
    }
    payload = {
        "to": LINE_TARGET_ID,
        "messages": [
            {"type": "text", "text": text_msg},
            {
                "type": "image",
                "originalContentUrl": image_url,
                "previewImageUrl": image_url,
            },
        ],
    }
    res = requests.post(url, headers=headers, json=payload, timeout=20)
    res.raise_for_status()


# ================= 主流程 =================
if __name__ == "__main__":
    rate = get_krw_to_twd_rate()
    p2_krw, p4_krw, market_date = fetch_garak_prices()

    p2_twd = round(p2_krw * rate)
    p4_twd = round(p4_krw * rate)

    df = update_history(today_str, p2_krw, p4_krw, p2_twd, p4_twd)
    generate_chart(df)
    img_url = upload_image(CHART_FILE)

    # 組合與截圖一完全一致的訊息格式
    message_text = (
        f"🍇 麝香葡萄（샤인머스켓）拍賣價格\n"
        f"📅 {today_str}   匯率 1 韓元 ≈ {rate:.4f} 台幣\n"
        f"------------------\n"
        f"• 2kg（特級）\n"
        f"   {p2_krw:,} 韓元 ≈ NT${p2_twd:,}\n"
        f"• 4kg（特級）\n"
        f"   {p4_krw:,} 韓元 ≈ NT${p4_twd:,}\n"
        f"------------------\n"
        f"資料來源：가락시장 (garakprice)\n"
        f"🕒 {time_str} 自動產生 ｜ 下方為走勢圖"
    )

    push_to_line(message_text, img_url)
    print("推播成功！")
