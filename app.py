# -*- coding: utf-8 -*-
"""抖音视频网页版下载工具

运行:  python app.py
然后在浏览器打开 http://127.0.0.1:5000
"""
import os
import re
import time

import requests
from flask import Flask, jsonify, request, render_template, send_from_directory, abort

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_DIR = os.path.join(BASE_DIR, "videos")
os.makedirs(VIDEO_DIR, exist_ok=True)

M_UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

app = Flask(__name__)


def extract_aweme_id(text):
    """从链接或文本里提取抖音视频ID（至少15位数字）"""
    m = re.search(r"(\d{15,})", text or "")
    return m.group(1) if m else None


def get_video_id(aweme_id):
    """从移动端分享页解析真实的 video_id（带重试）"""
    url = f"https://m.douyin.com/share/video/{aweme_id}"
    last_err = None
    for attempt in range(3):
        try:
            r = requests.get(
                url,
                headers={
                    "User-Agent": M_UA,
                    "Referer": "https://www.douyin.com/",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                },
                timeout=(10, 15),
            )
            if r.status_code == 200:
                m = re.search(r'"play_addr":\{"uri":"([^"]+)"', r.text)
                if not m:
                    m = re.search(r'"video_id":"([^"]+)"', r.text)
                if m:
                    return m.group(1)
                last_err = RuntimeError("分享页里找不到视频地址")
            else:
                last_err = RuntimeError(f"分享页返回状态 {r.status_code}")
        except Exception as e:
            last_err = e
        time.sleep(1)
    raise last_err or RuntimeError("分享页解析失败")


def fetch_video(video_id, no_wm):
    """请求视频流。no_wm=True 用无水印接口。返回响应对象；失败/超时返回 None"""
    base = (
        "https://aweme.snssdk.com/aweme/v1/play/"
        if no_wm
        else "https://aweme.snssdk.com/aweme/v1/playwm/"
    )
    url = f"{base}?video_id={video_id}"
    try:
        r = requests.get(
            url,
            headers={"User-Agent": M_UA, "Referer": "https://www.douyin.com/"},
            timeout=(10, 15),
            stream=True,
        )
    except Exception:
        return None
    ctype = r.headers.get("Content-Type", "")
    if r.status_code != 200 or "video" not in ctype.lower():
        return None
    return r


def is_valid_mp4(path):
    """校验文件是完整可用的 MP4（检查 ftyp box 且非空）"""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return False
    try:
        with open(path, "rb") as f:
            head = f.read(16)
        return b"ftyp" in head[:12]
    except Exception:
        return False


def download_aweme(aweme_id):
    """下载单个视频，返回结果字典。

    策略：下载到 .part 临时文件，完整下载并校验后才改名成正式文件，
    因此"文件已存在"一定对应一次完整下载。
    """
    nw_name = f"douyin_{aweme_id}_nowatermark.mp4"
    nw_path = os.path.join(VIDEO_DIR, nw_name)
    wm_path = os.path.join(VIDEO_DIR, f"douyin_{aweme_id}_watermarked.mp4")

    # 已有完整无水印 -> 直接复用，并顺手清理带水印残留
    if is_valid_mp4(nw_path):
        if os.path.exists(wm_path):
            os.remove(wm_path)
        return {
            "ok": True,
            "aweme_id": aweme_id,
            "filename": nw_name,
            "size": os.path.getsize(nw_path),
            "size_mb": round(os.path.getsize(nw_path) / 1024 / 1024, 2),
            "message": "文件已存在，直接使用",
        }

    video_id = get_video_id(aweme_id)

    for no_wm in (True, False):
        label = "nowatermark" if no_wm else "watermarked"
        final_name = f"douyin_{aweme_id}_{label}.mp4"
        final_path = os.path.join(VIDEO_DIR, final_name)
        tmp_path = final_path + ".part"
        try:
            r = fetch_video(video_id, no_wm=no_wm)
            if r is None:
                continue
            size = 0
            with open(tmp_path, "wb") as f:
                for chunk in r.iter_content(256 * 1024):
                    if chunk:
                        f.write(chunk)
                        size += len(chunk)
            # 下载完成但校验不过（异常/空）-> 丢弃，试下一个接口
            if not is_valid_mp4(tmp_path):
                os.remove(tmp_path)
                continue
            os.replace(tmp_path, final_path)
            # 拿到无水印后清掉带水印残留
            if no_wm and os.path.exists(wm_path):
                os.remove(wm_path)
            return {
                "ok": True,
                "aweme_id": aweme_id,
                "filename": final_name,
                "size": size,
                "size_mb": round(size / 1024 / 1024, 2),
                "message": "下载完成" if no_wm else "下载完成（带水印）",
            }
        except Exception:
            # 读取超时 / 网络中断：丢弃临时文件，尝试下一个接口
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            continue

    return {
        "ok": False,
        "aweme_id": aweme_id,
        "filename": None,
        "size": 0,
        "size_mb": 0,
        "message": "下载失败：视频接口不可用",
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/download_one", methods=["POST"])
def download_one():
    data = request.get_json(silent=True) or {}
    link = (data.get("link") or "").strip()
    aweme_id = extract_aweme_id(link)
    if not aweme_id:
        return jsonify(
            {
                "ok": False,
                "aweme_id": None,
                "filename": None,
                "size": 0,
                "size_mb": 0,
                "message": "链接里找不到视频ID",
            }
        )
    try:
        result = download_aweme(aweme_id)
    except Exception as e:
        result = {
            "ok": False,
            "aweme_id": aweme_id,
            "filename": None,
            "size": 0,
            "size_mb": 0,
            "message": f"下载出错: {e}",
        }
    return jsonify(result)


@app.route("/api/files")
def files():
    items = []
    for name in sorted(os.listdir(VIDEO_DIR), reverse=True):
        p = os.path.join(VIDEO_DIR, name)
        if os.path.isfile(p):
            items.append(
                {
                    "name": name,
                    "size_mb": round(os.path.getsize(p) / 1024 / 1024, 2),
                    "modified": time.strftime(
                        "%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p))
                    ),
                }
            )
    return jsonify({"files": items})


@app.route("/download/<path:filename>")
def download_file(filename):
    if ".." in filename or "/" in filename.replace("\\", "/"):
        abort(404)
    return send_from_directory(VIDEO_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    import threading
    import webbrowser

    print("抖音视频下载工具已启动")
    print("浏览器打开: http://127.0.0.1:5000")
    # 延迟打开浏览器，等服务完全就绪
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
