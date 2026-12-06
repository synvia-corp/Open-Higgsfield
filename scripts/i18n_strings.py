"""List the English text the app shows, so it can be translated (see web/js/i18n.js).

Reads the string literals in web/js/*.js and web/*.js (a literal joined to values with `+` or `${}` becomes a pattern
with {0}, {1}...), and merges a JSON list of the text on the rendered pages if you pass one:
    python scripts/i18n_strings.py [dom-strings.json] > strings.json
"""
import glob
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
LIT = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`')
CODEISH = re.compile(r"^[\w.#:\[\]>~*=\"' ,/%-]*$")      # a selector, a path, a class list, an id


def decode(raw: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": " ", "t": " "}.get(m.group(1), m.group(1)), raw)


def readable(text: str) -> bool:
    text = text.strip()
    letters = re.findall(r"[A-Za-z]{2,}", text)
    if not letters or len(text) < 3 or len(text) > 400:
        return False
    if re.search(r"https?://|^/|\.(js|css|png|svg|mp4|json)\b|function\s*\(|=>|\bvar\b|[{};]\s*$|<\w+[ >/]", text):
        return False
    if re.search(r"^[#.]|\[data-|data-\w+=|class=|btn btn-| · |from \$|\$\d|/1M|\bpx\b;|[a-z][A-Z][a-z]+\w*$", text) and " " not in text.strip("# "):
        return False
    if re.search(r"^[#.]|\[data-|data-\w+=|class=|btn btn-| · .* · |from \$|/1M", text):
        return False
    if " " not in text and re.fullmatch(r"[a-z]+(?:[A-Z][a-z0-9]*)+", text):         # a camelCase id
        return False
    if " " not in text and not re.search(r"[A-Z][a-z]", text):       # one lower-case word: an id, a key, a CSS value
        return False
    if " " not in text and CODEISH.match(text) and re.search(r"[-_.:#/\[\]=]", text):
        return False
    return True


def top_level_split(expr: str) -> list[str]:
    parts, depth, cur, quote, i = [], 0, "", "", 0
    while i < len(expr):
        ch = expr[i]
        if quote:
            cur += ch
            if ch == "\\" and i + 1 < len(expr):
                cur += expr[i + 1]
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'`":
            quote, cur = ch, cur + ch
        elif ch in "([{":
            depth, cur = depth + 1, cur + ch
        elif ch in ")]}":
            depth, cur = depth - 1, cur + ch
        elif ch == "+" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    parts.append(cur)
    return parts


def from_source(text: str) -> set[str]:
    found: set[str] = set()
    for line in text.splitlines():
        if "//" in line and line.strip().startswith("//"):
            continue
        for m in LIT.finditer(line):
            raw = next(g for g in m.groups() if g is not None)
            if m.group(3) is not None and "${" in raw:
                raw = re.sub(r"\$\{[^}]*\}", "\0", raw)
                n = iter(range(100))
                piece = re.sub("\0", lambda _: "{%d}" % next(n), decode(raw))
                if readable(re.sub(r"\{\d+\}", "", piece)):
                    found.add(piece.strip())
            elif readable(decode(raw)):
                found.add(decode(raw).strip())
        # "Frame " + n + " of " + total  ->  "Frame {0} of {1}"
        for m in re.finditer(r"(?:(?:\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')\s*\+\s*)+[^;]*", line):
            chain = m.group(0)
            depth = 0
            for i, ch in enumerate(chain):          # stop where the expression ends: an unmatched ) ] } or a comma
                if ch in "([{":
                    depth += 1
                elif ch in ")]}" or (ch == "," and depth == 0):
                    if ch == "," and depth == 0 or depth == 0:
                        chain = chain[:i]
                        break
                    depth -= 1
            parts = top_level_split(chain)
            out, n, has_lit = "", 0, False
            for part in parts:
                part = part.strip()
                lit = re.fullmatch(r"\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'", part)
                if lit:
                    out += decode(lit.group(1) if lit.group(1) is not None else lit.group(2))
                    has_lit = True
                else:
                    out += "{%d}" % n
                    n += 1
                    if len(parts) > 6:
                        break
            if has_lit and n and readable(re.sub(r"\{\d+\}", "", out)) and len(re.sub(r"\{\d+\}| ", "", out)) > 4:
                found.add(out.strip())
    return found


def main() -> None:
    found: set[str] = set()
    for path in glob.glob(str(WEB / "js" / "*.js")) + glob.glob(str(WEB / "*.js")):
        if "/i18n" in path:
            continue
        found |= from_source(Path(path).read_text())
    if len(sys.argv) > 1:
        for text in json.load(open(sys.argv[1])):
            if readable(text):
                found.add(re.sub(r"\s+", " ", text).strip())
    print(json.dumps(sorted(found), ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
