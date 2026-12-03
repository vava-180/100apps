# -*- coding: utf-8 -*-
"""
note インポート用 MT形式(txt) 生成スクリプト

各 dayXXX-*/README.md から、note に下書きとして取り込むための
MovableType(MT)形式テキストを1ファイルにまとめて書き出します。

- 形式: MT(txt)・UTF-8・1ファイル（note の「記事のインポート」で取り込み）
- タイトル: 1日1アプリ。100日チャレンジやってみる。-dayXXX　アプリ名
- 本文: README を note 用の構成(HTML)に変換し、先頭にヘッダー画像を埋め込み
- 日付: Day004 = 2026/6/25 を起点に1日ずつ加算（07:00）

※ ヘッダー画像は note の仕様上「http(s)で始まる画像URL」でないと取り込まれないため、
   GitHub Pages 上の公開URL（<img src="https://vava-180.github.io/...">）を使う。
"""

import os
import re
import glob
import html
from datetime import date, timedelta
from urllib.parse import quote

# ===== 設定 =====
REPO = r"C:\Users\kohei_papa\Desktop\Original App Folder\100apps"
START_DAY = 4
END_DAY = 90                      # 完成済みの範囲。後で増やして再実行すればよい
DAY4_DATE = date(2026, 6, 25)    # Day004 の日付（1日ずつ加算）
TIME_STR = "07:00:00 AM"
OUT = os.path.join(REPO, "0_note_object",
                   f"note-import-day{START_DAY:03d}-{END_DAY:03d}.txt")

PAGES_BASE = "https://vava-180.github.io/100apps"
HEADER_DIR_ENC = quote("ヘッダー画像")  # 日本語フォルダ名をURLエンコード
TITLE_PREFIX = "1日1アプリ。100日チャレンジやってみる。"

RULES = [
    "作るアプリはClaudeにお任せ。",
    "Claude Codeで作成する。",
    "Codexでレビューする。",
    "Codexレビュー結果を反映する。",
    "作成したらGitHubにPushする。",
    "30分で作成する。",
]
TOOLS = ["Claude チャット", "Claude Code CLI", "Codex プラグイン", "GitHub CLI"]


# ===== ユーティリティ =====
def find_folder(n):
    matches = sorted(glob.glob(os.path.join(REPO, f"day{n:03d}-*")))
    matches = [m for m in matches if os.path.isdir(m)]
    return matches[0] if matches else None


def read_readme(folder):
    p = os.path.join(folder, "README.md")
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        return f.read()


def extract_name(readme, n):
    """H1 「# Day 004: 西暦↔和暦…」からアプリ名を取り出す（末尾の（…）は除く）。"""
    m = re.search(r'^#\s*Day\s*0*%d\s*[:：]\s*(.+)$' % n, readme, re.M)
    if m:
        name = m.group(1).strip()
    else:
        m = re.search(r'^#\s+(.+)$', readme, re.M)
        name = m.group(1).strip() if m else f"Day{n}"
    name = re.sub(r'（[^（）]*）\s*$', '', name).strip()
    return name


def split_sections(readme):
    """README を intro と ##セクション に分ける（末尾の定型フッターは捨てる）。"""
    idx = readme.find("100日100アプリチャレンジ Day")
    if idx != -1:
        readme = readme[:idx].rstrip().rstrip('-').rstrip()

    intro_lines, sections, cur = [], [], None
    h1_seen = False
    for line in readme.split('\n'):
        if not h1_seen and re.match(r'^#\s+\S', line):
            h1_seen = True
            continue
        if not h1_seen:
            continue
        m = re.match(r'^##\s+(.*)$', line)
        if m:
            cur = [m.group(1).strip(), []]
            sections.append(cur)
        elif cur is None:
            intro_lines.append(line)
        else:
            cur[1].append(line)
    intro = '\n'.join(intro_lines).strip()
    sections = [(t, '\n'.join(b).strip()) for t, b in sections]
    return intro, sections


def inline(s):
    """行内の Markdown（リンク・太字・コード）を HTML にする。"""
    s = html.escape(s, quote=False)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',
               lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    return s


def convert_block(text):
    """段落・箇条書き・番号リスト・コードブロックを HTML に変換する。"""
    if not text.strip():
        return ''
    out, para, items, tag = [], [], None, None
    in_code, code_lines = False, []

    def flush_para():
        nonlocal para
        if para:
            out.append('<p>' + '<br>'.join(inline(x) for x in para) + '</p>')
            para = []

    def flush_list():
        nonlocal items, tag
        if items is not None:
            lis = ''.join(f'<li>{inline(x)}</li>' for x in items)
            out.append(f'<{tag}>{lis}</{tag}>')
            items, tag = None, None

    for raw in text.split('\n'):
        line = raw.rstrip()
        if line.strip().startswith('```'):
            if not in_code:
                flush_para(); flush_list(); in_code, code_lines = True, []
            else:
                out.append('<pre><code>' +
                           html.escape('\n'.join(code_lines)) + '</code></pre>')
                in_code = False
            continue
        if in_code:
            code_lines.append(raw)
            continue
        if not line.strip():
            flush_para(); flush_list()
            continue
        mul = re.match(r'^\s*[-*]\s+(.*)$', line)
        mol = re.match(r'^\s*\d+\.\s+(.*)$', line)
        if mul:
            flush_para()
            if tag != 'ul':
                flush_list(); tag, items = 'ul', []
            items.append(mul.group(1).strip())
        elif mol:
            flush_para()
            if tag != 'ol':
                flush_list(); tag, items = 'ol', []
            items.append(mol.group(1).strip())
        else:
            flush_list()
            para.append(line.strip())

    if in_code:
        out.append('<pre><code>' +
                   html.escape('\n'.join(code_lines)) + '</code></pre>')
    flush_para(); flush_list()
    return '\n'.join(out)


def build_body(n, folder, name, intro, sections):
    app_url = f"{PAGES_BASE}/{os.path.basename(folder)}"
    img_url = f"{PAGES_BASE}/0_note_object/{HEADER_DIR_ENC}/header_{n:03d}.png"
    p = []
    p.append(f'<p><img src="{img_url}" alt="1日1アプリ Day{n:03d}"></p>')
    p.append(f'<p>作ったアプリは<a href="{app_url}">コチラ</a>　'
             f'GitHubページは<a href="{PAGES_BASE}/">コチラ</a></p>')
    p.append('<h2>作成記録</h2>')
    p.append(f'<p>Day {n:03d}: {html.escape(name)}</p>')
    if intro:
        p.append(convert_block(intro))
    for title, body in sections:
        p.append(f'<h2>{html.escape(title)}</h2>')
        p.append(convert_block(body))
    p.append('<h2>スクリーンショット</h2>')
    p.append(f'<p>{TITLE_PREFIX}-day{n:03d}　{html.escape(name)}　★スクショを貼る</p>')
    p.append('<h2>ルール</h2>')
    p.append('<ol>' + ''.join(f'<li>{html.escape(r)}</li>' for r in RULES) + '</ol>')
    p.append('<h2>使うもの</h2>')
    p.append('<ul>' + ''.join(f'<li>{html.escape(t)}</li>' for t in TOOLS) + '</ul>')
    return '\n'.join(x for x in p if x.strip())


def mt_entry(title, dt, body_html):
    date_str = f"{dt.month:02d}/{dt.day:02d}/{dt.year} {TIME_STR}"
    return (
        f"TITLE: {title}\n"
        f"AUTHOR: \n"
        f"DATE: {date_str}\n"
        f"STATUS: Draft\n"
        f"ALLOW COMMENTS: 0\n"
        f"CONVERT BREAKS: 0\n"
        f"-----\n"
        f"BODY:\n"
        f"{body_html}\n"
        f"-----\n"
        f"--------\n"
    )


def main():
    entries, made, skipped = [], [], []
    for n in range(START_DAY, END_DAY + 1):
        folder = find_folder(n)
        readme = read_readme(folder) if folder else None
        if not folder or not readme:
            skipped.append(n)
            continue
        name = extract_name(readme, n)
        intro, sections = split_sections(readme)
        title = f"{TITLE_PREFIX}-day{n:03d}　{name}"
        dt = DAY4_DATE + timedelta(days=n - START_DAY)
        entries.append(mt_entry(title, dt, build_body(n, folder, name, intro, sections)))
        made.append(n)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(entries))

    size = os.path.getsize(OUT)
    print(f"出力: {OUT}")
    print(f"記事数: {len(made)}（day{made[0]:03d}〜day{made[-1]:03d}）" if made else "記事数: 0")
    print(f"サイズ: {size:,} バイト（上限20MB）")
    if skipped:
        print(f"スキップ（README無し等）: {skipped}")


if __name__ == "__main__":
    main()
