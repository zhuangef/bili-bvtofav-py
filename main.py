# -*- coding: utf-8 -*-
# ============================
#  B站批量收藏工具 
# ============================

import requests
import re
import time
import os

from config import COOKIE, FAV_ID, SLEEP

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X)",
    "Cookie": COOKIE,
    "Referer": "https://www.bilibili.com/"
}


def get_csrf():
    m = re.search(r"bili_jct=([^;]+)", COOKIE)
    return m.group(1) if m else ""


def extract_bv(text):
    m = re.search(r"BV[0-9A-Za-z]{10}", text)
    return m.group(0) if m else None


def get_video_info(bv):
    try:
        r = requests.get(
            "https://api.bilibili.com/x/web-interface/view",
            params={"bvid": bv},
            headers=HEADERS,
            timeout=15
        )
        data = r.json()
        if data.get("code") == 0:
            return data["data"]
    except Exception as e:
        print("获取视频信息失败:", e)
    return None


def add_favorite(aid):
    try:
        r = requests.post(
            "https://api.bilibili.com/x/v3/fav/resource/deal",
            data={
                "rid": aid,
                "type": 2,
                "add_media_ids": FAV_ID,
                "csrf": get_csrf()
            },
            headers=HEADERS,
            timeout=15
        )
        return r.json()
    except Exception as e:
        return {"code": -999, "message": str(e)}


def load_success():
    if not os.path.exists("success.txt"):
        return set()
    with open("success.txt", encoding="utf-8") as f:
        return {x.strip() for x in f}


def save(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def main():

    print("============================")
    print(" B站批量收藏工具 ")
    print("============================")


    if not get_csrf():
        print("错误：Cookie缺少 bili_jct")
        return


    done = load_success()


    if not os.path.exists("bv.txt"):
        print("找不到 bv.txt")
        return



    with open(
        "bv.txt",
        encoding="utf-8"
    ) as f:

        items=f.readlines()



    total=len(items)

    success_count=0
    fail_count=0
    skip_count=0
    current=0


    for item in items:


        bv=extract_bv(item)


        if not bv:
            continue


        current+=1


        print("--------------------------------")
        print(
            "[%d/%d] %s"
            %
            (
                current,
                total,
                bv
            )
        )


        if bv in done:

            skip_count+=1

            print(
                "状态: 已收藏，跳过"
            )

            continue


        info=get_video_info(bv)

        if not info:


            fail_count+=1


            print(
                "状态: 获取视频信息失败 ❌"
            )


            save(
                "failed.txt",
                bv+" 获取视频信息失败"
            )


            continue


        print(
            "标题:",
            info.get("title")
        )


        print(
            "UP主:",
            info.get("owner",{}).get("name")
        )


        result=add_favorite(
            info["aid"]
        )


        code=result.get(
            "code"
        )


        if code in [0,-304]:


            success_count+=1


            print(
                "结果: 收藏成功 ✅"
            )


            save(
                "success.txt",
                bv
            )


        else:


            fail_count+=1


            print(
                "结果: 收藏失败 ❌"
            )


            print(
                result
            )


            save(
                "failed.txt",
                bv+" "+str(result)
            )


        finished=(
            success_count+
            fail_count+
            skip_count
        )

        print(
            "成功:",
            success_count,
            "失败:",
            fail_count,
            "跳过:",
            skip_count,
            "进度: %.1f%%"
            %
            (
                finished/total*100
            )
        )

        time.sleep(
            SLEEP
        )

    print("\n============================")
    print("全部完成，任务结束")
    print("============================")


if __name__ == "__main__":
    main()
