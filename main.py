# -*- coding: utf-8 -*-
# ============================
#  B站批量收藏工具
# ============================

import requests
import re
import time
import os

from config import COOKIE, FAV_ID, FAV_NAME, SLEEP

HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X)",
    "Cookie": COOKIE,
    "Referer": "https://www.bilibili.com/"
}


FAVORITE_FULL_KEYWORDS = (
    "收藏夹已满",
    "收藏夹容量已达上限",
    "容量已达上限",
    "已达上限",
    "空间不足",
)


API_RETRY_TIMES = 3
API_RETRY_SLEEP = 2


def parse_api_response(response):
    try:
        return response.json()
    except ValueError as e:
        content_type = response.headers.get("Content-Type", "")
        preview = response.text.strip().replace("\n", " ")[:120]
        return {
            "code": -999,
            "message": (
                "接口返回的不是 JSON，可能是 Cookie 失效、访问过快或被风控拦截；"
                "HTTP状态码: %s; Content-Type: %s; 原始错误: %s; 响应片段: %s"
                % (response.status_code, content_type, e, preview or "<空响应>")
            ),
        }


def request_api(method, url, **kwargs):
    last_result = None
    for attempt in range(1, API_RETRY_TIMES + 1):
        try:
            response = requests.request(method, url, **kwargs)
            result = parse_api_response(response)
        except requests.RequestException as e:
            result = {"code": -999, "message": "网络请求失败: %s" % e}

        last_result = result
        if result.get("code") != -999 or attempt == API_RETRY_TIMES:
            return result

        print(
            "接口请求异常，第%d/%d次重试: %s"
            % (attempt, API_RETRY_TIMES, result.get("message"))
        )
        time.sleep(API_RETRY_SLEEP)

    return last_result


def get_csrf():
    m = re.search(r"bili_jct=([^;]+)", COOKIE)
    return m.group(1) if m else ""


def get_user_id():
    m = re.search(r"DedeUserID=([^;]+)", COOKIE)
    return m.group(1) if m else ""


def extract_bv(text):
    m = re.search(r"BV[0-9A-Za-z]{10}", text)
    return m.group(0) if m else None


def get_video_info(bv):
    data = request_api(
        "GET",
        "https://api.bilibili.com/x/web-interface/view",
        params={"bvid": bv},
        headers=HEADERS,
        timeout=15
    )
    if data.get("code") == 0:
        return data["data"]
    print("获取视频信息失败:", data)
    return None


def get_favorite_info(media_id):
    return request_api(
        "GET",
        "https://api.bilibili.com/x/v3/fav/folder/info",
        params={"media_id": media_id},
        headers=HEADERS,
        timeout=15
    )


def resolve_favorite_name():
    if FAV_NAME:
        return FAV_NAME

    result = get_favorite_info(FAV_ID)
    if result.get("code") == 0:
        title = result.get("data", {}).get("title")
        if title:
            return title

    return str(FAV_ID)


def add_favorite(aid, fav_id):
    return request_api(
        "POST",
        "https://api.bilibili.com/x/v3/fav/resource/deal",
        data={
            "rid": aid,
            "type": 2,
            "add_media_ids": fav_id,
            "csrf": get_csrf()
        },
        headers=HEADERS,
        timeout=15
    )


def create_favorite(title):
    return request_api(
        "POST",
        "https://api.bilibili.com/x/v3/fav/folder/add",
        data={
            "title": title,
            "intro": "",
            "privacy": 0,
            "csrf": get_csrf()
        },
        headers=HEADERS,
        timeout=15
    )


def is_favorite_full(result):
    message = str(result.get("message", ""))
    return any(keyword in message for keyword in FAVORITE_FULL_KEYWORDS)


def extract_created_favorite_id(result):
    data = result.get("data") or {}
    for key in ("id", "media_id", "fid"):
        if data.get(key):
            return str(data[key])
    return None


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


    if not get_user_id():
        print("错误：Cookie缺少 DedeUserID")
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
    current_fav_id=str(FAV_ID)
    base_fav_name=resolve_favorite_name()
    next_fav_index=1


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
        print("当前收藏夹:", current_fav_id)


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
            info["aid"],
            current_fav_id
        )

        if is_favorite_full(result):
            while True:
                new_fav_name = "%s%d" % (base_fav_name, next_fav_index)
                print("收藏夹已满，正在新建收藏夹:", new_fav_name)
                create_result = create_favorite(new_fav_name)
                new_fav_id = extract_created_favorite_id(create_result)

                if new_fav_id:
                    current_fav_id = new_fav_id
                    next_fav_index += 1
                    print("新收藏夹创建成功:", new_fav_name, current_fav_id)
                    result=add_favorite(
                        info["aid"],
                        current_fav_id
                    )
                    break

                next_fav_index += 1
                if create_result.get("code") == -101:
                    break
                if next_fav_index > 1000:
                    create_result["message"] = "新建收藏夹编号已超过1000，停止重试"
                    break
                print("新收藏夹创建失败，尝试下一个编号:", create_result)

            if not new_fav_id:
                result = create_result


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
