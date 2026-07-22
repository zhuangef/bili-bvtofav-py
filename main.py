# -*- coding: utf-8 -*-

import argparse
import os
import re
import time

from config import (
    COOKIE,
    FAV_ID,
    SLEEP,
    DAYS_LIMIT,
    MIN_DURATION_SECONDS,
    PAGE_SIZE,
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X)",
    "Cookie": COOKIE,
    "Referer": "https://www.bilibili.com/",
}

DYNAMIC_API = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/all"
FOLLOWINGS_API = "https://api.bilibili.com/x/relation/followings"
VIDEO_INFO_API = "https://api.bilibili.com/x/web-interface/view"
FAV_DEAL_API = "https://api.bilibili.com/x/v3/fav/resource/deal"


def get_cookie_value(name):
    m = re.search(r"(?:^|;\s*)" + re.escape(name) + r"=([^;]+)", COOKIE)
    return m.group(1) if m else ""


def get_csrf():
    return get_cookie_value("bili_jct")


def get_my_mid():
    return get_cookie_value("DedeUserID")


def extract_bv(text):
    m = re.search(r"BV[0-9A-Za-z]{10}", text)
    return m.group(0) if m else None


def parse_duration_seconds(text):
    if not text:
        return 0
    try:
        parts = [int(x) for x in str(text).split(":")]
    except ValueError:
        return 0
    total = 0
    for part in parts:
        total = total * 60 + part
    return total


def request_json(method, url, **kwargs):
    import requests

    try:
        r = requests.request(method, url, headers=HEADERS, timeout=15, **kwargs)
        return r.json()
    except Exception as e:
        return {"code": -999, "message": str(e)}


def get_video_info(bv):
    data = request_json("GET", VIDEO_INFO_API, params={"bvid": bv})
    if data.get("code") == 0:
        return data["data"]
    print("获取视频信息失败:", data)
    return None


def add_favorite(aid):
    return request_json(
        "POST",
        FAV_DEAL_API,
        data={
            "rid": aid,
            "type": 2,
            "add_media_ids": FAV_ID,
            "csrf": get_csrf(),
        },
    )


def load_success():
    if not os.path.exists("success.txt"):
        return set()
    with open("success.txt", encoding="utf-8") as f:
        return {x.strip() for x in f if x.strip()}


def save(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def get_followings(vmid):
    followings = []
    pn = 1
    while True:
        data = request_json(
            "GET",
            FOLLOWINGS_API,
            params={"vmid": vmid, "order_type": "", "ps": PAGE_SIZE, "pn": pn},
        )
        if data.get("code") != 0:
            print("获取关注列表失败:", data)
            break

        page_list = data.get("data", {}).get("list") or []
        if not page_list:
            break

        followings.extend(page_list)
        total = data.get("data", {}).get("total") or 0
        print("已获取关注UP主: %d/%s" % (len(followings), total or "未知"))

        if total and len(followings) >= total:
            break
        pn += 1
        time.sleep(SLEEP)

    return followings


def extract_archive_from_dynamic(item):
    modules = item.get("modules") or {}
    dynamic = modules.get("module_dynamic") or {}
    major = dynamic.get("major") or {}
    archive = major.get("archive")
    if not archive and item.get("type") == "DYNAMIC_TYPE_FORWARD":
        return extract_archive_from_dynamic(item.get("orig") or {})
    return archive


def get_up_recent_videos(mid, since_ts, min_duration):
    videos = []
    offset = None

    while True:
        params = {
            "host_mid": mid,
            "type": "video",
            "platform": "web",
            "features": "itemOpusStyle,listOnlyfans,opusBigCover,onlyfansVote,decorationCard,onlyfansAssetsV2,forwardListHidden,ugcDelete",
        }
        if offset:
            params["offset"] = offset

        data = request_json("GET", DYNAMIC_API, params=params)
        if data.get("code") != 0:
            print("获取UP主动态失败 mid=%s:" % mid, data)
            break

        payload = data.get("data") or {}
        items = payload.get("items") or []
        if not items:
            break

        reached_old = False
        for item in items:
            pub_ts = (item.get("modules") or {}).get("module_author", {}).get("pub_ts") or 0
            if pub_ts and pub_ts < since_ts:
                reached_old = True
                continue

            archive = extract_archive_from_dynamic(item)
            if not archive:
                continue

            duration = parse_duration_seconds(archive.get("duration_text"))
            if duration < min_duration:
                continue

            bvid = archive.get("bvid") or extract_bv(archive.get("jump_url", ""))
            aid = archive.get("aid")
            if bvid and aid:
                videos.append({
                    "bvid": bvid,
                    "aid": aid,
                    "title": archive.get("title", ""),
                    "duration": duration,
                })

        if reached_old or not payload.get("has_more"):
            break

        offset = payload.get("offset")
        if not offset:
            break
        time.sleep(SLEEP)

    return videos


def collect_video(video, done):
    bv = video["bvid"]
    if bv in done:
        print("状态: 已收藏，跳过")
        return "skip"

    aid = video.get("aid")
    if not aid:
        info = get_video_info(bv)
        if not info:
            save("failed.txt", bv + " 获取视频信息失败")
            return "fail"
        aid = info["aid"]
        video["title"] = info.get("title", video.get("title", ""))

    print("标题:", video.get("title"))
    result = add_favorite(aid)
    code = result.get("code")
    if code in [0, -304]:
        print("结果: 收藏成功 ✅")
        save("success.txt", bv)
        done.add(bv)
        return "success"

    print("结果: 收藏失败 ❌")
    print(result)
    save("failed.txt", bv + " " + str(result))
    return "fail"


def collect_from_file(done):
    if not os.path.exists("bv.txt"):
        print("找不到 bv.txt")
        return

    with open("bv.txt", encoding="utf-8") as f:
        items = f.readlines()

    total = len(items)
    stats = {"success": 0, "fail": 0, "skip": 0}
    current = 0

    for item in items:
        bv = extract_bv(item)
        if not bv:
            continue
        current += 1
        print("--------------------------------")
        print("[%d/%d] %s" % (current, total, bv))
        result = collect_video({"bvid": bv}, done)
        stats[result] += 1
        print_progress(stats, total)
        time.sleep(SLEEP)


def collect_from_followings(done):
    my_mid = get_my_mid()
    if not my_mid:
        print("错误：Cookie缺少 DedeUserID，无法获取自己的关注列表")
        return

    since_ts = int(time.time()) - DAYS_LIMIT * 24 * 60 * 60
    followings = get_followings(my_mid)
    total_up = len(followings)
    stats = {"success": 0, "fail": 0, "skip": 0}
    seen = set()

    for index, up in enumerate(followings, 1):
        mid = up.get("mid")
        name = up.get("uname", "")
        print("================================")
        print("[%d/%d] UP主: %s (%s)" % (index, total_up, name, mid))
        videos = get_up_recent_videos(mid, since_ts, MIN_DURATION_SECONDS)
        print("符合条件的视频数:", len(videos))

        for video in videos:
            bv = video["bvid"]
            if bv in seen:
                continue
            seen.add(bv)
            print("--------------------------------")
            print("视频:", bv)
            result = collect_video(video, done)
            stats[result] += 1
            print_progress(stats, max(len(seen), 1))
            time.sleep(SLEEP)

    print("扫描到符合条件的不重复视频:", len(seen))


def print_progress(stats, total):
    finished = stats["success"] + stats["fail"] + stats["skip"]
    print(
        "成功:", stats["success"],
        "失败:", stats["fail"],
        "跳过:", stats["skip"],
        "进度: %.1f%%" % (finished / total * 100 if total else 100),
    )


def parse_args():
    parser = argparse.ArgumentParser(description="B站批量收藏工具")
    parser.add_argument(
        "--source",
        choices=["file", "followings"],
        default="file",
        help="file: 从 bv.txt 收藏；followings: 收藏关注UP主最近动态中的视频",
    )
    return parser.parse_args()


def main():
    print("============================")
    print(" B站批量收藏工具 ")
    print("============================")

    if not get_csrf():
        print("错误：Cookie缺少 bili_jct")
        return

    done = load_success()
    args = parse_args()
    if args.source == "followings":
        collect_from_followings(done)
    else:
        collect_from_file(done)

    print("\n============================")
    print("全部完成，任务结束")
    print("============================")


if __name__ == "__main__":
    main()
