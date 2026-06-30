# -*- coding: utf-8 -*-
"""
note 再インポート用 MT形式(txt) 生成スクリプト（v2）

旧 make_note_import.py の不足点を直したもの。
  1) 各記事に「作成用プロンプト」を入れる（旧版は入っていなかった）
  2) ヘッダー画像を <img>（GitHub Pages の公開URL）で先頭に入れる
  3) スクリーンショットは画像があれば <img> で埋め込み、無ければ ★目印テキスト
  4) 対象を Day 12〜101 に（Day1〜11 は完成済みなので作らない）

あわせて、作成用プロンプト集（Day022〜101）を Markdown でも書き出す。

※ note の仕様メモ
  - インポートは「新しい下書き」を作る（既存の更新はできない）。
  - 見出し画像（サムネ）はインポートでは設定できない。本文先頭に画像を置く。
  - 画像は http(s) で始まる公開URLでないと取り込まれないため Pages URL を使う。
"""

import os
import re
import glob
import html
from datetime import date, timedelta
from urllib.parse import quote

# ===== 設定 =====
REPO = r"C:\Users\kohei_papa\Desktop\Original App Folder\100apps"
START_DAY = 12
END_DAY = 101
DAY4_DATE = date(2026, 6, 25)      # Day004 = 2026/6/25 起点（1日ずつ加算）
START_DAY_FOR_DATE = 4
TIME_STR = "07:00:00 AM"

NOTE_DIR = os.path.join(REPO, "0_note_object")
OUT_IMPORT = os.path.join(NOTE_DIR, f"note-import-day{START_DAY:03d}-{END_DAY:03d}-v2.txt")
OUT_PROMPTS = os.path.join(
    NOTE_DIR, "Claude code用プロンプト(note貼り付け用)",
    "claude-code-prompts-day021-101.md")

PROMPTS_SRC = os.path.join(
    NOTE_DIR, "Claude code用プロンプト(note貼り付け用)",
    "claude-code-prompts-day002-020.md")

PAGES_BASE = "https://vava-180.github.io/100apps"
HEADER_DIR_ENC = quote("ヘッダー画像")
HEADER_DIR = os.path.join(NOTE_DIR, "ヘッダー画像")
SHOTS_DIR = os.path.join(NOTE_DIR, "screenshots")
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

# フェーズ別の「技術・制約」最終行（共通）
COMMON_CONSTRAINTS = ["外部APIは使わない", "初心者向けの日本語コメントを付ける"]


# ===== README ユーティリティ =====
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
    """H1 「# Day 022: 複数CSV結合ツール（Python）」→ アプリ名（末尾（…）除く）。"""
    m = re.search(r'^#\s*Day\s*0*%d\s*[:：]\s*(.+)$' % n, readme, re.M)
    if m:
        name = m.group(1).strip()
    else:
        m = re.search(r'^#\s+(.+)$', readme, re.M)
        name = m.group(1).strip() if m else f"Day{n}"
    name = re.sub(r'（[^（）]*）\s*$', '', name).strip()
    return name


def split_sections(readme):
    """README を intro と ##セクションに分ける（末尾の定型フッターは捨てる）。"""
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


def section_items(sections, *names):
    """指定セクション（最初に見つかったもの）の箇条書き項目をリストで返す。"""
    for title, body in sections:
        if any(title.startswith(nm) for nm in names):
            items = []
            for line in body.split('\n'):
                m = re.match(r'^\s*(?:[-*]|\d+\.)\s+(.*)$', line)
                if m:
                    items.append(m.group(1).strip())
            return items
    return []


# ===== 作成用プロンプト =====
def detect_main_file(folder):
    """成果物のメインファイルを推定する。"""
    base = os.path.basename(folder)
    if os.path.isfile(os.path.join(folder, "index.html")):
        return "index.html"
    if os.path.isfile(os.path.join(folder, "lib", "main.dart")):
        return "lib/main.dart"
    for ext in ("*.bas", "*.py"):
        hits = sorted(glob.glob(os.path.join(folder, ext)))
        if hits:
            return os.path.basename(hits[0])
    # それ以外は最初のソースっぽいファイル
    for f in sorted(os.listdir(folder)):
        if f.lower() not in ("readme.md",) and not f.endswith(".png"):
            if os.path.isfile(os.path.join(folder, f)):
                return f
    return base + " 一式"


def phase_constraint(n, sections):
    """技術・制約の先頭行（フェーズ／READMEの『使った技術』から）。"""
    tech = section_items(sections, "使った技術")
    if tech:
        # 「Python（標準ライブラリ csv のみ・外部通信なし）」等をそのまま使う
        return re.sub(r'\s*[（(].*$', '', tech[0]).strip() or tech[0]
    if n <= 20:
        return "HTML / CSS / JavaScript の1ファイル完結（index.html）"
    if n <= 40:
        return "Python（標準ライブラリ中心）"
    if n <= 65:
        return "VBA（Excel / PowerPoint / Outlook）"
    if n <= 90:
        return "Flutter（Dart）"
    return "用途に合った言語"


def make_completion(usage_items, features, intro):
    """完成の条件を 使い方/実行手順 から2〜3点に要約する。
    使い方がコードブロック等で取れない日は、機能の先頭2点で代用する。"""
    skip = ("index.html", "ブラウザで開く", "ダブルクリック", "起動", "python ",
            "ターミナル", "flutter ", "開く", "VBE", "標準モジュール", "インポート")
    picked = []
    for it in usage_items:
        if any(s in it for s in skip):
            continue
        picked.append(it)
        if len(picked) >= 3:
            break
    if not picked:
        # 使い方が拾えない（コードブロック等）日は機能で代用
        picked = features[:2]
    if not picked and intro:
        picked = [intro.split('\n')[0].strip()]
    return picked


def build_prompt_text(n, folder, readme):
    """READMEから『作成用プロンプト』本文（```内の中身）を組み立てる。"""
    name = extract_name(readme, n)
    intro, sections = split_sections(readme)
    intro_line = intro.split('\n')[0].strip() if intro else f"{name}。"
    features = section_items(sections, "機能")[:7]
    usage = section_items(sections, "使い方", "実行手順", "操作")
    completion = make_completion(usage, features, intro)

    base = os.path.basename(folder)
    main_file = detect_main_file(folder)
    constraint = phase_constraint(n, sections)

    lines = []
    lines.append(f"Day {n:03d} のアプリを作ってください。")
    lines.append("")
    lines.append("【作るもの】")
    lines.append(intro_line)
    lines.append("")
    lines.append("【完成の条件】")
    for c in (completion or [intro_line]):
        lines.append(f"- {c}")
    lines.append("")
    lines.append("【ほしい機能】")
    for f in (features or ["（READMEの機能を参照）"]):
        lines.append(f"- {f}")
    lines.append("")
    lines.append("【技術・制約】")
    lines.append(f"- {constraint}")
    for c in COMMON_CONSTRAINTS:
        lines.append(f"- {c}")
    lines.append("")
    lines.append("【成果物】")
    lines.append(f"- {base}/{main_file}")
    lines.append(f"- {base}/README.md（day-README-template.md の形式）")
    lines.append("")
    lines.append("実装の前に、何を作るかを一言で説明してから始めてください。")
    return '\n'.join(lines)


def parse_existing_prompts(path):
    """既存プロンプト集(.md)から day -> ```内本文 を取り出す。"""
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        text = f.read()
    result = {}
    # 「## Day 0XX: ...」見出し → 直後の ``` ブロック
    pat = re.compile(r'^##\s*Day\s*0*(\d+).*?\n+```(.*?)```', re.S | re.M)
    for m in pat.finditer(text):
        day = int(m.group(1))
        body = m.group(2).strip('\n')
        result[day] = body
    return result


# ===== 本文 HTML 変換（旧版と同じ）=====
def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',
               lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    return s


def convert_block(text):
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


def has_header(n):
    return os.path.isfile(os.path.join(HEADER_DIR, f"header_{n:03d}.png"))


def has_shot(n):
    return os.path.isfile(os.path.join(SHOTS_DIR, f"day{n:03d}.png"))


def build_body(n, folder, readme, prompt_text):
    name = extract_name(readme, n)
    intro, sections = split_sections(readme)
    app_url = f"{PAGES_BASE}/{os.path.basename(folder)}"
    p = []

    # ヘッダー画像（公開URL）
    if has_header(n):
        img_url = f"{PAGES_BASE}/0_note_object/{HEADER_DIR_ENC}/header_{n:03d}.png"
        p.append(f'<p><img src="{img_url}" alt="1日1アプリ Day{n:03d}"></p>')

    # リンク
    p.append(f'<p>作ったアプリは<a href="{app_url}">コチラ</a>　'
             f'GitHubページは<a href="{PAGES_BASE}/">コチラ</a></p>')

    # 作成記録
    p.append('<h2>作成記録</h2>')
    p.append(f'<p>Day {n:03d}: {html.escape(name)}</p>')
    if intro:
        p.append(convert_block(intro))

    # 作成用プロンプト（★今回の追加）
    p.append('<h2>作成用プロンプト</h2>')
    p.append('<pre><code>' + html.escape(prompt_text) + '</code></pre>')

    # README 本文セクション
    for title, body in sections:
        p.append(f'<h2>{html.escape(title)}</h2>')
        p.append(convert_block(body))

    # スクリーンショット
    p.append('<h2>スクリーンショット</h2>')
    if has_shot(n):
        shot_url = f"{PAGES_BASE}/0_note_object/screenshots/day{n:03d}.png"
        p.append(f'<p><img src="{shot_url}" alt="day{n:03d} スクリーンショット"></p>')
    else:
        p.append(f'<p>{TITLE_PREFIX}-day{n:03d}　{html.escape(name)}　★スクショを貼る</p>')

    # ルール・使うもの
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
    existing = parse_existing_prompts(PROMPTS_SRC)

    entries = []
    prompt_md = ["# Claude Code 投入用プロンプト集（Day 021〜101）",
                 "",
                 "READMEから各日の「作成用プロンプト」を起こしたものです。",
                 "（Day 002〜020 は別ファイル claude-code-prompts-day002-020.md にあります）",
                 "note の各下書きにも同じ内容を埋め込んでいます。",
                 ""]
    made, no_header, no_shot, generated_days = [], [], [], []

    for n in range(START_DAY, END_DAY + 1):
        folder = find_folder(n)
        readme = read_readme(folder) if folder else None
        if not folder or not readme:
            continue
        name = extract_name(readme, n)

        # プロンプト：12〜21は既存を再利用、22〜101は生成
        if n in existing:
            prompt_text = existing[n]
        else:
            prompt_text = build_prompt_text(n, folder, readme)
            generated_days.append(n)
            prompt_md.append(f"## Day {n:03d}: {name}")
            prompt_md.append("")
            prompt_md.append("```")
            prompt_md.append(prompt_text)
            prompt_md.append("```")
            prompt_md.append("")
            prompt_md.append("---")
            prompt_md.append("")

        title = f"{TITLE_PREFIX}-day{n:03d}　{name}"
        dt = DAY4_DATE + timedelta(days=n - START_DAY_FOR_DATE)
        entries.append(mt_entry(title, dt, build_body(n, folder, readme, prompt_text)))
        made.append(n)
        if not has_header(n):
            no_header.append(n)
        if not has_shot(n):
            no_shot.append(n)

    with open(OUT_IMPORT, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(entries))
    with open(OUT_PROMPTS, "w", encoding="utf-8", newline="\n") as f:
        f.write('\n'.join(prompt_md))

    print(f"インポートtxt: {OUT_IMPORT}")
    print(f"  記事数: {len(made)}（day{made[0]:03d}〜day{made[-1]:03d}）")
    print(f"  サイズ: {os.path.getsize(OUT_IMPORT):,} バイト（上限20MB）")
    print(f"プロンプト集: {OUT_PROMPTS}")
    print(f"  新規生成: {len(generated_days)}件（day{generated_days[0]:03d}〜day{generated_days[-1]:03d}）")
    print(f"  既存再利用: day12〜21（{len([n for n in made if n in existing])}件）")
    print(f"ヘッダー画像なし: {no_header or 'なし'}")
    print(f"スクショなし({len(no_shot)}件): {no_shot}")


if __name__ == "__main__":
    main()
