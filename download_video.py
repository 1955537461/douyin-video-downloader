# -*- coding: utf-8 -*-
"""从抖音下载视频：解析 share 页拿 video_id，优先无水印接口"""
import requests, re, json, urllib.parse, sys, os

VIDEO_ID = "7667877271705735857"
M_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def get_video_id(aweme_id):
    url = f"https://m.douyin.com/share/video/{aweme_id}"
    r = requests.get(url, headers={
        "User-Agent": M_UA,
        "Referer": "https://www.douyin.com/",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"share page status {r.status_code}")

    # 提取 play_addr 中的 video_id
    m = re.search(r'"play_addr":\{"uri":"([^"]+)"', r.text)
    if not m:
        m = re.search(r'"video_id":"([^"]+)"', r.text)
    if not m:
        raise RuntimeError("无法从页面解析 video_id")
    return m.group(1)


def download_video(video_id, no_wm=True):
    base = "https://aweme.snssdk.com/aweme/v1/play/" if no_wm else "https://aweme.snssdk.com/aweme/v1/playwm/"
    url = f"{base}?video_id={video_id}"
    headers = {
        "User-Agent": M_UA,
        "Referer": "https://www.douyin.com/",
    }
    r = requests.get(url, headers=headers, timeout=60, stream=True)
    ctype = r.headers.get("Content-Type", "")
    print(f"  try {base.split('/')[-2]}: status={r.status_code} type={ctype} len={r.headers.get('Content-Length')}")
    if r.status_code != 200 or "video" not in ctype.lower():
        return None
    return r


def main():
    aweme_id = VIDEO_ID
    if len(sys.argv) > 1:
        m = re.search(r"(\d{15,})", sys.argv[1])
        if not m:
            print("参数里找不到视频ID（至少15位数字）")
            sys.exit(1)
        aweme_id = m.group(1)
    print(f"视频ID: {aweme_id}")

    print("1) 解析视频ID...")
    video_id = get_video_id(aweme_id)
    print("   video_id =", video_id)

    out_path = None
    for no_wm in (True, False):
        print("2) 下载视频...")
        r = download_video(video_id, no_wm=no_wm)
        if r is None:
            print("   失败，尝试另一种接口")
            continue
        label = "nowatermark" if no_wm else "watermarked"
        out_path = os.path.join(OUT_DIR, f"douyin_{aweme_id}_{label}.mp4")
        size = 0
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(1024 * 256):
                if chunk:
                    f.write(chunk)
                    size += len(chunk)
        print(f"   已保存: {out_path} ({size/1024/1024:.1f} MB)")
        break

    if out_path is None:
        print("下载失败")
        sys.exit(1)


if __name__ == "__main__":
    main()
