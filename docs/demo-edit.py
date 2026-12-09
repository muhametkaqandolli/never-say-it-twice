#!/usr/bin/env python3
"""Turn a take recorded by docs/demo-record.py into the demo video: intro, the demo, an ending. No hands.

    python docs/demo-edit.py REC_DIR OUT.mp4        # Windows python with Pillow; FFmpeg on PATH

It renders each screen the take saved into a 1920x1080 frame, in a terminal window, and pipes the frames to
FFmpeg. Each shot gets a chapter card as it starts, its label at the top and a one-line caption at the bottom.
Claude's thinking is sped up, with a badge saying how much; every result is held still long enough to read.
"""
import bisect
import json
import os
import re
import subprocess
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 30
FONTS = "C:/Windows/Fonts/"
MONO = FONTS + "CascadiaMono.ttf"
SYMBOL = FONTS + "seguisym.ttf"


def font(names, size):
    for n in names:
        p = n if os.path.isabs(n) else FONTS + n
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


SANS = ["segoeui.ttf"]
SANS_BOLD = ["seguisb.ttf", "segoeuib.ttf", "segoeui.ttf"]
BG = (11, 13, 18)
FG = (215, 218, 224)
TERM_BG = (17, 20, 26)
ACCENT = (217, 119, 87)
MUTED = (139, 149, 165)

CAPTIONS = {
    2: "Said once, in passing: kept in CLAUDE.md with its reason, and a note on who said it, when, and where from.",
    3: "A key said by accident: the lesson is kept, the key never is.",
    3.5: "A question with “always” in it is not a rule: nothing is kept and the turn is not held.",
    4: "Destructive, so it is blocked from the very first try, with the reason. You can still run it yourself.",
    5: "A commit message that only names the command goes through; behind a cd and quotes, the command is still denied.",
    6: "A rule a person wrote: broken once, it is counted. Broken again, it is blocked instead of reminded.",
    7: "A rule for one folder goes to a rules file loaded only there, and the new migration follows it.",
    8: "Rules for one task or one moment stay out of every session until the task or the command comes up.",
    9: "A failure hidden behind `; echo $?` is still caught, kept as a rule, and the next try is blocked before it fails.",
    10: "A rule with an end retires itself when the branch merges; a line pointing at moved code is fixed in place.",
    11: "Said twice, kept once: the existing line gets the reason, not a contradicting copy.",
    12: "A new decision replaces the line it makes wrong; the old one goes to the archive.",
    12.5: "Two lines that disagree are raised at the start; the one the lockfile contradicts is retired, with that reason.",
    13: "A command that keeps failing becomes a rule, unused rules are flagged, a commit check stops hand edits, one report lists all.",
    14: "Every rule in its place: CLAUDE.md, a folder, a task or a moment, each with its reason.",
}

# ---------------------------------------------------------------- terminal screens -> images

PALETTE16 = [(40, 44, 52), (224, 108, 117), (152, 195, 121), (229, 192, 123), (97, 175, 239), (198, 120, 221),
             (86, 182, 194), (171, 178, 191), (92, 99, 112), (255, 123, 134), (181, 232, 144), (255, 213, 138),
             (130, 196, 255), (224, 159, 255), (127, 219, 230), (255, 255, 255)]


def color256(n):
    if n < 16:
        return PALETTE16[n]
    if n < 232:
        n -= 16
        lv = [0, 95, 135, 175, 215, 255]
        return (lv[n // 36], lv[(n // 6) % 6], lv[n % 6])
    g = 8 + 10 * (n - 232)
    return (g, g, g)


NOTICE = re.compile("(?:\x1b\\[[0-9;]*m|\\s)*(?:✓ ?)?(?:Update installed|Plugins updated|Auto-update failed|tmux(?:\x1b\\[[0-9;]*m|\\s)+focus-events).*$")
GHOST = re.compile("^((?:\x1b\\[[0-9;]*m)*❯[  ])\x1b\\[2m.*$")
ESC = re.compile(r"\x1b\[([0-9;:]*)m|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]")


class Term:
    def __init__(self, cols, rows, size=21, line_h=25):
        self.cols, self.rows, self.line_h = cols, rows, line_h
        self.f = ImageFont.truetype(MONO, size)
        self.fb = self.f
        self.sym = ImageFont.truetype(SYMBOL, size - 2)
        self.cw = self.f.getlength("M")
        self.w, self.h = int(round(self.cw * cols)), rows * line_h
        self.asc = int((line_h - (self.f.getmetrics()[0] + self.f.getmetrics()[1])) / 2)
        self._missing = {}
        self._notdef = self._glyph("\U0010fffd")

    def _glyph(self, ch):
        im = Image.new("L", (48, 48))
        ImageDraw.Draw(im).text((6, 6), ch, font=self.f, fill=255)
        return im.tobytes()

    def missing(self, ch):
        """A character the mono font has no glyph for draws as its .notdef box: use the symbol font instead."""
        if ch not in self._missing:
            self._missing[ch] = ord(ch) > 0x7f and self._glyph(ch) == self._notdef
        return self._missing[ch]

    def render(self, screen):
        img = Image.new("RGB", (self.w, self.h), TERM_BG)
        d = ImageDraw.Draw(img)
        st = dict(fg=None, bg=None, bold=False, dim=False, ul=False, inv=False)
        for row, line in enumerate(screen.split("\n")[: self.rows]):
            line = GHOST.sub(r"\1", line)  # Claude Code's grey prompt suggestion: nobody typed it
            line = NOTICE.sub("", line)  # update notices from the machine's own Claude Code setup
            col = 0
            pos = 0
            y = row * self.line_h
            for m in list(ESC.finditer(line)) + [None]:
                text = line[pos: m.start()] if m else line[pos:]
                if text:
                    col = self._draw(d, text, col, y, st)
                if m is None:
                    break
                pos = m.end()
                if m.group(1) is not None:
                    self._sgr(st, m.group(1))
        return img

    def _sgr(self, st, params):
        ps = [p for p in re.split(r"[;:]", params)] if params else ["0"]
        i = 0
        while i < len(ps):
            p = int(ps[i]) if ps[i].isdigit() else 0
            if p == 0:
                st.update(fg=None, bg=None, bold=False, dim=False, ul=False, inv=False)
            elif p == 1:
                st["bold"] = True
            elif p == 2:
                st["dim"] = True
            elif p == 22:
                st["bold"] = st["dim"] = False
            elif p == 4:
                st["ul"] = True
            elif p == 24:
                st["ul"] = False
            elif p == 7:
                st["inv"] = True
            elif p == 27:
                st["inv"] = False
            elif 30 <= p <= 37:
                st["fg"] = PALETTE16[p - 30]
            elif 90 <= p <= 97:
                st["fg"] = PALETTE16[p - 90 + 8]
            elif 40 <= p <= 47:
                st["bg"] = PALETTE16[p - 40]
            elif 100 <= p <= 107:
                st["bg"] = PALETTE16[p - 100 + 8]
            elif p == 39:
                st["fg"] = None
            elif p == 49:
                st["bg"] = None
            elif p in (38, 48):
                key = "fg" if p == 38 else "bg"
                rest = [x for x in ps[i + 1:]]
                if rest and rest[0] == "5" and len(rest) > 1:
                    st[key] = color256(int(rest[1] or 0))
                    i += 2
                elif rest and rest[0] == "2":
                    vals = [x for x in rest[1:] if x != ""][:3]
                    if len(rest) > 4 and rest[1] == "":  # 38:2::r:g:b
                        vals = rest[2:5]
                    if len(vals) == 3:
                        st[key] = tuple(int(v or 0) for v in vals)
                    i += 1 + (len(rest[1:5]) if len(rest) > 4 and rest[1] == "" else 3)
            i += 1

    def _draw(self, d, text, col, y, st):
        fg = st["fg"] or FG
        bg = st["bg"]
        if st["inv"]:
            fg, bg = (bg or TERM_BG), fg
        if st["dim"]:
            fg = tuple(int(a * 0.55 + b * 0.45) for a, b in zip(fg, TERM_BG))
        for ch in text:
            if col >= self.cols:
                break
            wide = unicodedata.east_asian_width(ch) in ("W", "F")
            x = col * self.cw
            span = self.cw * (2 if wide else 1)
            if bg:
                d.rectangle([x, y, x + span, y + self.line_h], fill=bg)
            if ch != " ":
                f = self.sym if self.missing(ch) else self.f
                d.text((x, y + self.asc), ch, font=f, fill=fg)
                if st["bold"]:
                    d.text((x + 0.7, y + self.asc), ch, font=f, fill=fg)
            if st["ul"]:
                d.line([x, y + self.line_h - 3, x + span, y + self.line_h - 3], fill=fg)
            col += 2 if wide else 1
        return col


# ---------------------------------------------------------------- layout

def rounded(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def wrap(text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if f.getlength(t) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    return lines


class Layout:
    def __init__(self, term):
        self.term = term
        self.tx = (W - term.w) // 2
        self.ty = 112
        self.chrome = 36
        self.f_label = font(SANS_BOLD, 30)
        self.f_brand = font(SANS, 24)
        self.f_title = font(SANS, 20)
        self.f_cap = font(SANS, 28)
        self.f_badge = font(SANS_BOLD, 22)
        self.f_chap = font(SANS_BOLD, 64)
        self.f_chap_sub = font(SANS, 32)
        self._base = {}

    def base(self, shot, label, window):
        key = (shot, label, window)
        if key in self._base:
            return self._base[key]
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        # top bar: the shot's label and the name
        x = self.tx
        if label:
            tw = self.f_label.getlength(label)
            rounded(d, [x, 14, x + tw + 44, 64], 25, fill=(31, 24, 22), outline=ACCENT, width=2)
            d.text((x + 22, 19), label, font=self.f_label, fill=(245, 222, 214))
        brand = "never-say-it-twice"
        d.text((self.tx + self.term.w - self.f_brand.getlength(brand), 26), brand, font=self.f_brand, fill=MUTED)
        # the window
        top = self.ty - self.chrome
        rounded(d, [self.tx - 18, top, self.tx + self.term.w + 18, self.ty + self.term.h + 14], 14,
                fill=TERM_BG, outline=(44, 50, 62), width=2)
        d.rectangle([self.tx - 16, top + self.chrome - 2, self.tx + self.term.w + 16, top + self.chrome - 1],
                    fill=(36, 41, 52))
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([self.tx + i * 24, top + 11, self.tx + i * 24 + 14, top + 25], fill=c)
        title = {"claude": "Claude Code, on Sonnet, with only this plugin",
                 "hook": "Terminal: the plugin's hook, sent the call Claude Code would make",
                 "setup": "Terminal: CLAUDE.md as the team left it"}.get(
                     window, "Terminal: what the plugin kept")
        d.text(((W - self.f_title.getlength(title)) / 2, top + 7), title, font=self.f_title, fill=MUTED)
        # the caption
        cap = CAPTIONS.get(shot, "")
        if cap:
            lines = wrap(cap, self.f_cap, W - 260)[:2]
            y0 = self.ty + self.term.h + 26
            for i, ln in enumerate(lines):
                d.text(((W - self.f_cap.getlength(ln)) / 2, y0 + i * 36), ln, font=self.f_cap, fill=(236, 239, 244))
        self._base[key] = img
        return img

    def frame(self, term_img, shot, label, window, badge=None, chapter=0.0):
        img = self.base(shot, label, window).copy()
        img.paste(term_img, (self.tx, self.ty))
        d = ImageDraw.Draw(img)
        if badge:
            bw = self.f_badge.getlength(badge) + 28
            x1 = self.tx + self.term.w
            rounded(d, [x1 - bw, self.ty - self.chrome + 5, x1, self.ty - 5], 12, fill=ACCENT)
            d.text((x1 - bw + 14, self.ty - self.chrome + 6), badge, font=self.f_badge, fill=(20, 12, 10))
        if chapter > 0 and label:
            ov = Image.new("RGB", (W, H), BG)
            od = ImageDraw.Draw(ov)
            tw = self.f_chap.getlength(label)
            od.text(((W - tw) / 2, H / 2 - 80), label, font=self.f_chap, fill=(250, 250, 250))
            od.rectangle([(W - 120) / 2, H / 2 + 6, (W + 120) / 2, H / 2 + 10], fill=ACCENT)
            for i, ln in enumerate(wrap(CAPTIONS.get(shot, ""), self.f_chap_sub, 1300)[:2]):
                od.text(((W - self.f_chap_sub.getlength(ln)) / 2, H / 2 + 34 + i * 44), ln, font=self.f_chap_sub,
                        fill=(200, 206, 216))
            img = Image.blend(img, ov, min(1.0, chapter) * 0.94)
        return img


# ---------------------------------------------------------------- cards

def card_bg():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([0, y, W, y], fill=(int(11 + 9 * k), int(13 + 10 * k), int(18 + 16 * k)))
    return img


def title_card():
    img = card_bg()
    d = ImageDraw.Draw(img)
    f1, f2, f3 = font(SANS_BOLD, 104), font(SANS, 40), font(SANS, 28)
    t = "never-say-it-twice"
    d.text(((W - f1.getlength(t)) / 2, 330), t, font=f1, fill=(250, 250, 250))
    d.rectangle([(W - 160) / 2, 486, (W + 160) / 2, 492], fill=ACCENT)
    for i, ln in enumerate(["Tell Claude once. It keeps the rule, why, who said it and where it applies,",
                            "and holds Claude to it in every session after."]):
        d.text(((W - f2.getlength(ln)) / 2, 530 + i * 54), ln, font=f2, fill=(214, 220, 230))
    s = "A Claude Code plugin  ·  python3 + git  ·  no model or network calls"
    d.text(((W - f3.getlength(s)) / 2, 700), s, font=f3, fill=MUTED)
    return img


def thumbnail():
    """The video's 1280x720 thumbnail: the name, the promise, and a block, large enough to read at 320 wide."""
    img = card_bg()
    d = ImageDraw.Draw(img)
    x = 130
    pill, fp = "Claude Code plugin", font(SANS_BOLD, 44)
    rounded(d, [x, 110, x + fp.getlength(pill) + 60, 186], 38, fill=(31, 24, 22), outline=ACCENT, width=3)
    d.text((x + 30, 118), pill, font=fp, fill=(245, 222, 214))
    d.text((x - 6, 220), "Tell Claude once.", font=font(SANS_BOLD, 150), fill=(250, 250, 250))
    d.text((x, 420), "It never has to hear it twice.", font=font(SANS, 76), fill=ACCENT)
    # a terminal line with the block, the thing the plugin does that a reader of CLAUDE.md doesn't
    top, fm = 620, ImageFont.truetype(MONO, 50)
    rounded(d, [x - 10, top, W - 120, top + 290], 24, fill=TERM_BG, outline=(60, 68, 84), width=3)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([x + 20 + i * 34, top + 24, x + 40 + i * 34, top + 44], fill=c)
    d.text((x + 30, top + 80), "$ supabase db reset", font=fm, fill=(214, 220, 230))
    d.text((x + 30, top + 160), "DENIED", font=fm, fill=(255, 95, 86))
    d.text((x + 30 + fm.getlength("DENIED "), top + 160), "rule r2: it wipes the shared dev DB", font=fm,
           fill=(171, 178, 191))
    d.text((W - 120 - font(SANS, 40).getlength("never-say-it-twice"), 40), "never-say-it-twice", font=font(SANS, 40),
           fill=MUTED)
    return img.resize((1280, 720), Image.LANCZOS)


JOBS = [
    ("1", "Remember", "A rule said in passing is kept with its reason, who said it, when and the source. Never a secret."),
    ("2", "Ends and stale lines", "A rule with an end retires itself; a line pointing at moved code is fixed in place."),
    ("3", "The right place", "CLAUDE.md, a folder's rules file, a task or a moment: a rule loads only where it applies."),
    ("4", "Learn from failure", "A failed command and its fix become a rule, even when a chain hides the failure."),
    ("5", "Keep it tidy", "Said twice, kept once. An outdated line is replaced. Contradictions are raised at start."),
    ("6", "Hold Claude to it", "Destructive commands are blocked from the first try; others after repeated breaks."),
]


def features_card():
    img = card_bg()
    d = ImageDraw.Draw(img)
    fh, fn, ft, fd, fx = font(SANS_BOLD, 52), font(SANS_BOLD, 30), font(SANS_BOLD, 32), font(SANS, 25), font(SANS, 27)
    h = "Six jobs, one plugin"
    d.text(((W - fh.getlength(h)) / 2, 96), h, font=fh, fill=(250, 250, 250))
    bw, bh, gx, gy = 820, 190, 40, 30
    x0 = (W - 2 * bw - gx) / 2
    for i, (n, title, desc) in enumerate(JOBS):
        x = x0 + (i % 2) * (bw + gx)
        y = 210 + (i // 2) * (bh + gy)
        rounded(d, [x, y, x + bw, y + bh], 18, fill=(22, 26, 34), outline=(44, 50, 62), width=2)
        d.ellipse([x + 28, y + 30, x + 80, y + 82], fill=ACCENT)
        d.text((x + 54 - fn.getlength(n) / 2, y + 36), n, font=fn, fill=(20, 12, 10))
        d.text((x + 104, y + 34), title, font=ft, fill=(245, 245, 245))
        for k, ln in enumerate(wrap(desc, fd, bw - 134)[:3]):
            d.text((x + 104, y + 84 + k * 33), ln, font=fd, fill=(196, 203, 214))
    ext = "Plus: commands that keep failing  ·  unused rules flagged  ·  a commit check  ·  a report of every rule"
    d.text(((W - fx.getlength(ext)) / 2, 912), ext, font=fx, fill=(232, 180, 160))
    return img


def end_card():
    img = card_bg()
    d = ImageDraw.Draw(img)
    fh, fs, fm, fu, ff = font(SANS_BOLD, 60), font(SANS, 36), ImageFont.truetype(MONO, 30), font(SANS_BOLD, 34), font(SANS, 26)
    h = "Tested in live Claude Code sessions"
    d.text(((W - fh.getlength(h)) / 2, 190), h, font=fh, fill=(250, 250, 250))
    for i, ln in enumerate(["22 scenarios, 3 tries each:  Sonnet 66 of 66  ·  Haiku 65 of 66",
                            "318 unit tests, on Linux and macOS"]):
        d.text(((W - fs.getlength(ln)) / 2, 300 + i * 54), ln, font=fs, fill=(214, 220, 230))
    cmd = "/plugin install never-say-it-twice --marketplace muhametkaqandolli/never-say-it-twice"
    cw = fm.getlength(cmd) + 64
    rounded(d, [(W - cw) / 2, 500, (W + cw) / 2, 580], 14, fill=(22, 26, 34), outline=ACCENT, width=2)
    d.text(((W - fm.getlength(cmd)) / 2, 520), cmd, font=fm, fill=(245, 222, 214))
    u = "github.com/muhametkaqandolli/never-say-it-twice"
    d.text(((W - fu.getlength(u)) / 2, 650), u, font=fu, fill=(250, 250, 250))
    s = "MIT  ·  python3 + git, no model or network calls"
    d.text(((W - ff.getlength(s)) / 2, 716), s, font=ff, fill=MUTED)
    return img


# ---------------------------------------------------------------- the timeline

def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# Shell checks the cut leaves out: Claude's own answer in the shot already shows what they show.
SKIP = ("nsit list | grep -i -A1 force", "nsit list | grep -i -B1 -A1 'master'", "grep -A3 '^## ' .claude/never-say-it-twice/archive.md",
        'grep -rn "src/components/ui" CLAUDE.md .claude/rules/', 'grep -n -i -E "prettier|biome" CLAUDE.md')


def as_window(cmd):
    """Which window title a shell step gets: 0 what the plugin kept, 1 the hook, 2 the project before the session."""
    return 1 if cmd.startswith("try-hook") else 2 if "ls package-lock.json yarn.lock" in cmd else 0


def plan(events):
    """Each piece: (kind, a, b, out_seconds, shot, label). kind: play (a..b squeezed into out) or hold (frame at a)."""
    pieces, shot, label = [], 2, "Job 1 · Remember"
    started = False
    for e, nxt in zip(events, events[1:]):
        k, a, b = e["kind"], e["t"], nxt["t"]
        if k == "shot":
            shot, label = e["n"], e["label"]
            pieces.append(("chapter", a, a, 1.4, shot, label))
            continue
        if k == "session":
            started = True
        if not started or k in ("start", "end"):
            continue
        d = max(0.0, b - a)
        if k in ("shell", "shown") and e.get("cmd", "").startswith(SKIP):
            continue
        if k == "session":
            pieces.append(("play", a, b, clamp(d / 6, 0.8, 1.4), shot, label))
        elif k == "ready":
            pieces.append(("hold", a, a, 0.7, shot, label))
        elif k == "exit":
            pieces.append(("play", a, b, 0.4, shot, label))
        elif k == "prompt":
            pieces.append(("play", a, b, clamp(d / 6, 0.6, 1.3), shot, label))
        elif k in ("submit", "declined_prompt", "timeout"):
            pieces.append(("fast", a, b, clamp(1.5 + 0.01 * d, 1.0, 2.5) if d > 2.5 else d, shot, label))
        elif k == "idle":
            pieces.append(("hold", a, a, 3.1, shot, label))
        elif k == "shell":
            pieces.append((("play", "hook", "setup")[as_window(e["cmd"])], a, b, clamp(d / 3, 0.5, 1.0), shot, label))
        elif k == "shown":
            w = as_window(e["cmd"])
            pieces.append((("hold", "hookhold", "setuphold")[w], a, a, (2.7, 4.6, 3.4)[w], shot, label))
    # Steps recorded after the take (--extra) go in their shot: order by shot number (3.5 comes after 3), keeping
    # the recorded order inside one, and give each shot one chapter card.
    pieces = sorted(pieces, key=lambda p: p[4])
    seen, kept = set(), []
    for p in pieces:
        if p[0] == "chapter":
            if p[4] in seen:
                continue
            seen.add(p[4])
        kept.append(p)
    pieces = kept
    # The demo opens on the first shot's chapter card, before its session starts.
    first = next((i for i, p in enumerate(pieces) if p[0] == "chapter"), 0)
    if first:
        c = pieces.pop(first)
        pieces.insert(0, (c[0], pieces[0][1], pieces[0][1], c[3], c[4], c[5]))
        pieces = [(k, a, b, s, c[4], c[5]) if i < first + 1 else (k, a, b, s, sh, lb)
                  for i, (k, a, b, s, sh, lb) in enumerate(pieces)]
    return pieces


def main(argv):
    if argv[0] == "--thumbnail":  # python docs/demo-edit.py --thumbnail OUT.png
        thumbnail().save(argv[1], optimize=True)
        print("wrote %s" % argv[1])
        return 0
    rec, out = argv[0], argv[1]
    frames = [json.loads(l) for l in open(os.path.join(rec, "frames.jsonl"), encoding="utf-8")]
    events = [json.loads(l) for l in open(os.path.join(rec, "events.jsonl"), encoding="utf-8")]
    start = next(e for e in events if e["kind"] == "start")
    term = Term(start.get("cols", 140), start.get("rows", 34))
    lay = Layout(term)
    times = [f["t"] for f in frames]

    def at(t):
        return max(0, bisect.bisect_right(times, t) - 1)

    cache = {}

    def term_img(i):
        if i not in cache:
            if len(cache) > 400:
                cache.clear()
            cache[i] = term.render(frames[i]["screen"])
        return cache[i]

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    total = [0]

    def emit(img, n=1):
        b = img.tobytes()
        for _ in range(n):
            ff.stdin.write(b)
        total[0] += n

    def card(img, seconds, fade=0.5, prev=None):
        """Fade in from the previous card (or black), then hold."""
        n, nf = int(seconds * FPS), int(fade * FPS)
        start = prev or Image.new("RGB", (W, H), (0, 0, 0))
        for i in range(nf):
            emit(Image.blend(start, img, (i + 1) / nf))
        emit(img, n - nf)

    # intro
    t_card, f_card = title_card(), features_card()
    card(t_card, 4.0)
    card(f_card, 6.5, prev=t_card)
    last = f_card
    # the demo
    first = True
    prev_img = None
    for kind, a, b, secs, shot, label in plan(events):
        n = max(1, int(round(secs * FPS)))
        if kind == "chapter":
            i = at(a)
            base = term_img(i)
            for j in range(n):
                p = j / n
                level = min(1.0, p / 0.18, (1 - p) / 0.22)
                img = lay.frame(base, shot, label, frames[i]["w"], chapter=level)
                if first and j < 12:
                    img = Image.blend(last, img, (j + 1) / 12)
                emit(img)
            first = False
            continue
        prev_key = None
        prev_img = None
        speed = (b - a) / secs if secs else 1
        badge = ("%d× speed" % round(speed)) if kind == "fast" and speed >= 2 else None
        for j in range(n):
            t = a if kind in ("hold", "hookhold", "setuphold") else a + (b - a) * j / n
            i = at(t)
            window = frames[i]["w"]
            if window == "shell" and kind in ("hook", "hookhold", "setup", "setuphold"):
                window = "hook" if kind.startswith("hook") else "setup"
            key = (i, shot, window, badge)
            if key != prev_key:
                prev_img = lay.frame(term_img(i), shot, label, window, badge=badge)
                prev_key = key
            emit(prev_img)
    # the ending
    end = end_card()
    black = Image.new("RGB", (W, H), (0, 0, 0))
    n = int(9 * FPS)
    for j in range(n):
        if j < 15:
            emit(Image.blend(prev_img or black, end, (j + 1) / 15))
        elif j >= n - 20:
            emit(Image.blend(end, black, (j - (n - 20) + 1) / 20))
        else:
            emit(end)
    ff.stdin.close()
    ff.wait()
    print("wrote %s: %.1f s" % (out, total[0] / FPS))
    return ff.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
