#!/usr/bin/env python3
"""Build vocabulary.html and vocabulary.pdf from words.json.

Usage: python3 build_pdf.py

vocabulary.html  self-contained (images + audio embedded); clicking a speaker
                 plays the pronunciation in place, offline, without navigation.
                 Opens in review mode: words that are due are shown with the
                 meaning hidden; after self-grading, the next review date is
                 scheduled at growing intervals. Progress is kept per browser
                 in localStorage. index.html is the same page for GitHub Pages.
vocabulary.pdf   static copy rendered by headless Chrome; PDF viewers such as
                 WPS cannot play embedded audio, so its speakers stay as links
                 to the online audio.
Missing pronunciation audio is downloaded once into audio/ (US accent).
"""
import base64
import html
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TTS_VOICE = "Samantha"  # macOS voice used when no dictionary recording exists
AUDIO_URL = "https://dict.youdao.com/dictvoice?type=2&audio="  # type=2: US, type=1: UK

SPEAKER = (
    '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">'
    '<path d="M3 9v6h4l5 4V5L7 9H3z" fill="currentColor"/>'
    '<path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8.5 8.5 0 0 1 0 12" fill="none" '
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>'
)

CSS = """
@page { size: A4; margin: 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: "PingFang SC", "Helvetica Neue", Arial, sans-serif; color: #1f2933;
       font-size: 11pt; line-height: 1.55; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 2mm; }
.sub { color: #7b8794; font-size: 9pt; margin-bottom: 6mm; }
.card { display: flex; gap: 6mm; border: 1px solid #d9e2ec; border-radius: 3mm;
        padding: 5mm; margin-bottom: 6mm; break-inside: avoid; }
.pic { flex: 0 0 62mm; }
.pic img { width: 62mm; height: 44mm; object-fit: cover; border-radius: 2mm; display: block; }
.cap { font-size: 8.5pt; color: #52606d; margin-top: 1.5mm; }
.credit { font-size: 6.5pt; color: #9aa5b1; }
.credit a { color: inherit; text-decoration: none; }
.txt { flex: 1; min-width: 0; }
.head { display: flex; align-items: center; gap: 3mm; flex-wrap: wrap; }
.word { font-size: 19pt; font-weight: 700; font-family: Georgia, "Times New Roman", serif; }
.ipa { color: #52606d; font-family: "Lucida Sans Unicode", "Arial Unicode MS", sans-serif; }
.pos { color: #7b8794; font-style: italic; }
a.spk { display: inline-flex; align-items: center; justify-content: center; width: 8mm;
        height: 8mm; border-radius: 50%; background: #e6f0ff; color: #1d5fd1;
        text-decoration: none; }
.meaning { font-size: 12pt; margin: 2mm 0 1mm; }
.phrase { margin: 1.5mm 0; display: flex; align-items: center; gap: 2mm; flex-wrap: wrap; }
.phrase b { font-family: Georgia, serif; }
.phrase a.spk { width: 6.5mm; height: 6.5mm; }
.ex { border-left: 3px solid #bcccdc; padding-left: 3mm; margin: 2.5mm 0; }
.ex .en { font-family: Georgia, serif; font-style: italic; }
.ex .zh { color: #52606d; font-size: 10pt; }
.origin { background: #fff8e6; border-radius: 2mm; padding: 2mm 3mm; margin: 2mm 0;
          font-size: 10pt; }
.origin .tag { display: inline-block; background: #f0b429; color: #fff; font-size: 8pt;
               border-radius: 1mm; padding: 0 1.5mm; margin-right: 2mm; }
@media print { a.spk.local { display: none; } }
a.spk.on { background: #1d5fd1; color: #fff; }
@media screen { body { max-width: 190mm; margin: 10mm auto; padding: 0 5mm; } a.spk { cursor: pointer; } }
.note { font-size: 9.5pt; color: #52606d; }
.date { font-size: 8pt; color: #9aa5b1; margin-top: 1.5mm; }
.prompt, #bar, #status, #actions { display: none; }
@media screen {
  .sub { display: none; }
  #bar { display: flex; gap: 2mm; margin: 3mm 0; }
  #bar button { flex: 1; padding: 2.5mm; border: 1px solid #bcccdc; background: #fff;
                border-radius: 2mm; font: inherit; color: #52606d; }
  #bar button.sel { background: #1d5fd1; border-color: #1d5fd1; color: #fff; }
  #status { display: block; color: #52606d; font-size: 10pt; margin-bottom: 4mm; }
  body.review .card { display: none; }
  body.review .card.current { display: flex; }
  .card.masked .pic, .card.masked .meaning, .card.masked .origin, .card.masked .phrase,
  .card.masked .ex, .card.masked .note, .card.masked .date { display: none; }
  .card.masked .prompt { display: block; margin-top: 3mm; }
  .prompt .q { color: #52606d; font-size: 10pt; }
  .prompt .sent { font-family: Georgia, serif; font-size: 14pt; margin-top: 2mm; }
  .prompt mark { background: #ffe8a3; padding: 0 1mm; border-radius: 1mm; }
  body.review #actions.show { display: flex; gap: 3mm; position: sticky; bottom: 0;
        background: #fff; padding: 3mm 0 calc(3mm + env(safe-area-inset-bottom)); }
  #actions button { flex: 1; padding: 4mm 2mm; border: 0; border-radius: 2.5mm;
                    font: inherit; font-size: 12pt; color: #fff; background: #1d5fd1; }
  #actions #btn-no { background: #d64545; }
  #actions #btn-yes { background: #2f9e5b; }
  #actions button[hidden] { display: none; }
}
@media screen and (max-width: 640px) {
  body { margin: 4mm auto; padding: 0 4mm; }
  .card { flex-direction: column; gap: 3mm; padding: 4mm; }
  .pic { flex: none; }
  .pic img { width: 100%; height: auto; aspect-ratio: 3 / 2; }
  a.spk { width: 11mm; height: 11mm; }
  .phrase a.spk { width: 9mm; height: 9mm; }
}
"""


JS = """
document.querySelectorAll('a.spk').forEach(function (a) {
  var audio = new Audio(a.dataset.audio);
  audio.addEventListener('playing', function () { a.classList.add('on'); });
  audio.addEventListener('ended', function () { a.classList.remove('on'); a.dataset.done = '1'; });
  a.addEventListener('click', function (ev) {
    ev.preventDefault();
    audio.currentTime = 0;
    audio.play().catch(function (err) { a.dataset.error = String(err); });
  });
});

// ---- spaced-repetition review; progress lives in this browser only ----
(function () {
  var KEY = 'vocab-srs-v1';
  var STEPS = [1, 3, 7, 14, 30, 60, 120];  // days until the next review
  function iso(d) {
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }
  function addDays(n) { var d = new Date(); d.setDate(d.getDate() + n); return iso(d); }
  var store = {};
  try { store = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (err) { store = {}; }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (err) {} }

  var today = iso(new Date());
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card'));
  function dueDate(c) { var s = store[c.dataset.word]; return s ? s.due : today; }
  var queue = cards.filter(function (c) { return dueDate(c) <= today; })
                   .sort(function (x, y) { return dueDate(x) < dueDate(y) ? -1 : 1; });
  var total = queue.length, revealed = false, mode = total ? 'review' : 'all';

  var $ = function (id) { return document.getElementById(id); };
  function nextDue() {
    var dates = cards.map(dueDate).filter(function (d) { return d > today; }).sort();
    return dates.length ? ' 下次复习：' + dates[0] + '。' : '';
  }
  function render() {
    cards.forEach(function (c) { c.classList.remove('current', 'masked'); });
    document.body.classList.toggle('review', mode === 'review');
    $('tab-review').classList.toggle('sel', mode === 'review');
    $('tab-all').classList.toggle('sel', mode === 'all');
    $('tab-review').textContent = '复习（' + queue.length + '）';
    $('tab-all').textContent = '全部单词（' + cards.length + '）';
    var active = mode === 'review' && queue.length > 0;
    $('actions').classList.toggle('show', active);
    if (mode === 'all') {
      $('status').textContent = (queue.length ? '有 ' + queue.length + ' 个单词待复习。' : '今天没有待复习的单词。') + nextDue();
    } else if (!active) {
      $('status').textContent = (total ? '今天的复习完成了，共 ' + total + ' 个。' : '今天没有待复习的单词。') + nextDue();
    } else {
      queue[0].classList.add('current');
      if (!revealed) queue[0].classList.add('masked');
      $('status').textContent = '先自己回想，再看答案。还剩 ' + queue.length + ' 个。';
      $('btn-show').hidden = revealed;
      $('btn-no').hidden = $('btn-yes').hidden = !revealed;
    }
  }
  function grade(ok) {
    var c = queue.shift(), w = c.dataset.word, s = store[w] || { level: 0 };
    if (ok) {
      var lvl = c.dataset.missed ? 0 : Math.min(s.level || 0, STEPS.length - 1);
      store[w] = { level: Math.min(lvl + 1, STEPS.length - 1), due: addDays(STEPS[lvl]) };
    } else {  // forgotten: interval resets and the card comes back in this session
      c.dataset.missed = '1';
      store[w] = { level: 0, due: today };
      queue.push(c);
    }
    save();
    revealed = false;
    render();
    window.scrollTo(0, 0);
  }
  $('tab-review').onclick = function () { mode = 'review'; revealed = false; render(); };
  $('tab-all').onclick = function () { mode = 'all'; render(); };
  $('btn-show').onclick = function () { revealed = true; render(); };
  $('btn-no').onclick = function () { grade(false); };
  $('btn-yes').onclick = function () { grade(true); };
  render();
})();
"""


def e(s):
    return html.escape(str(s or ""))


def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def audio_file(text):
    """Return (local audio path, online_url or None) for `text`.

    Single words use the dictionary recording, downloaded on first use. The
    online service has no audio for most phrases; those are synthesized
    locally with the macOS `say` voice instead.
    """
    stem = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    folder = HERE / "audio"
    folder.mkdir(exist_ok=True)
    mp3, m4a = folder / f"{stem}.mp3", folder / f"{stem}.m4a"
    url = AUDIO_URL + urllib.parse.quote(text)
    if mp3.exists():
        return mp3, url
    if m4a.exists():
        return m4a, None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        if len(data) < 1000:
            raise OSError(f"only {len(data)} bytes")
        mp3.write_bytes(data)
        return mp3, url
    except OSError as err:
        print(f"no online audio for {text!r} ({err}); synthesizing with `say`")
    aiff = folder / f"{stem}.aiff"
    subprocess.run(["say", "-v", TTS_VOICE, "-o", str(aiff), text], check=True)
    subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", str(aiff), str(m4a)], check=True)
    aiff.unlink()
    return m4a, None


def speaker(text):
    path, url = audio_file(text)
    src = data_uri(path, "audio/mpeg" if path.suffix == ".mp3" else "audio/mp4")
    if url:
        return f'<a class="spk" href="{e(url)}" data-audio="{src}" title="发音">{SPEAKER}</a>'
    return f'<a class="spk local" href="#" data-audio="{src}" title="发音">{SPEAKER}</a>'


def card(w):
    pic = ""
    if w.get("image") and (HERE / w["image"]).exists():
        credit = e(w.get("image_credit"))
        if w.get("image_source"):
            credit = f'<a href="{e(w["image_source"])}">{credit}</a>'
        pic = (
            f'<div class="pic"><img src="{data_uri(HERE / w["image"], "image/jpeg")}">'
            f'<div class="cap">{e(w.get("image_caption"))}</div>'
            f'<div class="credit">{credit}</div></div>'
        )
    phrase = ""
    if w.get("phrase"):
        phrase = (
            f'<div class="phrase"><b>{e(w["phrase"])}</b>{speaker(w["phrase"])}'
            f'<span>{e(w.get("phrase_meaning"))}</span></div>'
        )
    example = ""
    if w.get("example"):
        example = (
            f'<div class="ex"><div class="en">{e(w["example"])}</div>'
            f'<div class="zh">{e(w.get("example_zh"))}</div></div>'
        )
    note = f'<div class="note">{e(w["note"])}</div>' if w.get("note") else ""
    origin = ""
    if w.get("origin"):
        origin = f'<div class="origin"><span class="tag">已知词 → 新用法</span>{e(w["origin"])}</div>'
    sentence = w.get("source") or w.get("example") or w.get("phrase") or w["word"]
    marked = re.sub(rf"\b({re.escape(e(w['word']))}(?:e?s)?)\b", r"<mark>\1</mark>", e(sentence), flags=re.I)
    prompt = (
        f'<div class="prompt"><div class="q">这里的 <b>{e(w["word"])}</b> 是什么意思？</div>'
        f'<div class="sent">{marked}</div></div>'
    )
    return (
        f'<div class="card" data-word="{e(w["word"])}">{pic}<div class="txt">'
        f'<div class="head"><span class="word">{e(w["word"])}</span>{speaker(w["word"])}'
        f'<span class="ipa">{e(w.get("ipa"))}</span><span class="pos">{e(w.get("pos"))}</span></div>{prompt}'
        f'<div class="meaning">{e(w.get("meaning"))}</div>'
        f"{origin}{phrase}{example}{note}"
        f'<div class="date">记录于 {e(w.get("date"))}</div>'
        f"</div></div>"
    )


def main():
    words = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    body = "\n".join(card(w) for w in reversed(words))  # newest first
    page = (
        '<!doctype html><html lang="zh"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>单词本</title><style>{CSS}</style></head><body>"
        f'<h1>单词本</h1><div class="sub">共 {len(words)} 词 · 点击喇叭图标播放发音</div>'
        '<div id="bar"><button id="tab-review"></button><button id="tab-all"></button></div>'
        '<div id="status"></div>'
        f"{body}"
        '<div id="actions"><button id="btn-show">显示答案</button>'
        '<button id="btn-no" hidden>不记得</button><button id="btn-yes" hidden>记得</button></div>'
        f"<script>{JS}</script></body></html>"
    )
    html_path = HERE / "vocabulary.html"
    pdf_path = HERE / "vocabulary.pdf"
    html_path.write_text(page, encoding="utf-8")
    (HERE / "index.html").write_text(page, encoding="utf-8")  # served by GitHub Pages
    result = subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={pdf_path}", html_path.as_uri()],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0 or not pdf_path.exists():
        sys.exit(f"Chrome failed ({result.returncode}): {result.stderr[-800:]}")
    print(f"{pdf_path} ({len(words)} words)")


if __name__ == "__main__":
    main()
