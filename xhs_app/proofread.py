"""本地校稿只处理明确的搭配和用户指定的词组。智能校稿逐段验证。"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from xhs_source import UserError

# 用上下文约束同音替换，避免把食物「小红薯」或「登陆火星」一律改掉。
RULES = [
    (r"(?:小红薯|小红叔|小红树)(?=上搜|上发|博主|账号|笔记|链接|平台|视频|客户端|[Aa][Pp][Pp])", "小红书"),
    (r"登陆(?=账号|帐号|账户|网站|小红书|界面|密码|页面|软件|微信|网页|客户端)", "登录"),
    (r"(?<=扫码)登陆", "登录"),
    (r"视屏(?=链接|播放|剪辑|文件|转写|教程|字幕|号|里|中|博主)", "视频"),
    (r"音平(?=文件|格式|转写|轨道)", "音频"),
    (r"逐子稿|逐字搞|逐字槁", "逐字稿"),
    (r"帐户密马|账户密马", "账户密码"),
    (r"(?<=微信)公重号|(?<=微信)公众好", "公众号"),
    (r"(?<=人工)智能大模形", "智能大模型"),
    (r"(?<=运算)放大气|(?<=差分)放大气", "放大器"),
    (r"二级管(?=的正向|的反向|电路|导通|截止)|(?<=发光)二级管", "二极管"),
    (r"三级管(?=的基极|的集电极|的发射极|放大电路|导通|截止)", "三极管"),
    (r"(?<=触发器的)时中信号|时钟信好", "时钟信号"),
    (r"([，。；：、])\1+", r"\1"),
    (r"，[ \t]*([。！？；])", r"\1"),
    (r"(?<=[\u4e00-\u9fff])[ \t]+(?=[，。！；：、？])", ""),
]


def dictionary(value):
    entries = {}
    for i, line in enumerate(value.splitlines(), 1):
        if not line.strip():
            continue
        words = [s.strip() for s in line.split("=")]
        if len(words) != 2 or not all(words) or max(map(len, words)) > 80:
            raise UserError(f"词表第 {i} 行请按「常错词=正确词」填写，每个词不超过 80 字。")
        entries[words[0]] = words[1]
    return entries


def local(text, words=None):
    if words:
        pattern = "|".join(map(re.escape, sorted(words, key=len, reverse=True)))
        text = re.sub(pattern, lambda match: words[match.group()], text)
    for pattern, replacement in RULES:
        text = re.sub(pattern, replacement, text)
    return text


def chunks(text, limit=1200):
    while len(text) > limit:
        cut = max(text.rfind(c, limit//2, limit) for c in "。？！\n；.!?")
        end = cut + 1 if cut >= 0 else limit
        yield text[:end]
        text = text[end:]
    if text:
        yield text


def validate(before, after):
    def plain(s):
        return re.sub(r"[\s，。；：、！？,.!?;:“”‘’]", "", s)
    def numbers(s):
        return re.findall(r"\d+(?:\.\d+)?%?|[零〇一二三四五六七八九十百千万亿两]+", s)
    a, b = plain(before), plain(after)
    if (not b or numbers(before) != numbers(after) or
            after.count("\n") != before.count("\n") or
            abs(len(a)-len(b)) > max(2, len(a)*.05) or
            SequenceMatcher(None,a,b,autojunk=False).ratio() < .85):
        raise UserError("智能校稿改动过大或数字、分段有变化，本次仅保留原稿。")
    return after


def smart(text, correct, cancel_check, progress):
    out, done = [], 0
    for block in chunks(text):
        cancel_check()
        progress(done, len(text))
        stripped = block.strip()
        if stripped:
            revised = correct(stripped).strip()
            block = block.replace(stripped, validate(stripped, revised), 1)
        out.append(block)
        done += len(block)
    return "".join(out)

