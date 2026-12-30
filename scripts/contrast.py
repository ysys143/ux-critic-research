#!/usr/bin/env python3
"""두 sRGB 색의 WCAG 2.x 대비를 계산한다.

종료 코드: 0 기준 충족, 1 기준 미달, 2 입력 오류.
"""
import argparse
import json
import re
import sys

MINIMUM = {"text": 4.5, "large-text": 3.0, "non-text": 3.0, "text-aaa": 7.0, "large-text-aaa": 4.5}
NUMBER = r"(\d+(?:\.\d+)?|\.\d+)"
RGB = re.compile(
    rf"rgba?\(\s*{NUMBER}\s*[, ]\s*{NUMBER}\s*[, ]\s*{NUMBER}\s*(?:[,/]\s*{NUMBER}(%?)\s*)?\)", re.I
)


def parse(text):
    """(R, G, B, 불투명도)를 돌려준다. RGB는 0~255, 불투명도는 0~1이다."""
    text = text.strip()
    if re.fullmatch(r"#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", text, re.I):
        digits = text[1:]
        if len(digits) < 6:
            digits = "".join(c * 2 for c in digits)
        values = [int(digits[i : i + 2], 16) for i in range(0, len(digits), 2)]
        return (*values[:3], values[3] / 255 if len(values) == 4 else 1.0)
    match = RGB.fullmatch(text)
    if match:
        rgb = [float(match[i]) for i in (1, 2, 3)]
        alpha = 1.0 if match[4] is None else float(match[4]) / (100 if match[5] else 1)
        if max(rgb) <= 255 and alpha <= 1:
            return (*rgb, alpha)
    raise ValueError(f"지원하지 않는 색: {text!r} (#hex, rgb(), rgba()만 지원)")


def over(top, bottom):
    """반투명한 top을 불투명한 bottom 위에 겹친 색."""
    a = top[3]
    return (*(top[i] * a + bottom[i] * (1 - a) for i in range(3)), 1.0)


def luminance(color):
    linear = []
    for channel in color[:3]:
        c = channel / 255
        linear.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background, base=None):
    fg, bg = parse(foreground), parse(background)
    if bg[3] < 1:
        if base is None:
            raise ValueError("배경이 반투명합니다. 그 아래의 불투명한 색을 --base로 지정하세요")
        under = parse(base)
        if under[3] < 1:
            raise ValueError("--base는 불투명해야 합니다")
        bg = over(bg, under)
    light, dark = sorted((luminance(over(fg, bg)), luminance(bg)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("foreground")
    parser.add_argument("background")
    parser.add_argument("--base", help="반투명 배경 아래의 불투명한 색")
    parser.add_argument("--kind", choices=MINIMUM, default="text")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        ratio = contrast(args.foreground, args.background, args.base)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    needed = MINIMUM[args.kind]
    ok = ratio >= needed  # 반올림한 값으로 판정하지 않는다
    if args.json:
        print(json.dumps({"ratio": ratio, "minimum": needed, "kind": args.kind, "pass": ok}))
    else:
        print(f"대비 {ratio:.3f}:1, 기준 {needed}:1 ({args.kind}), {'충족' if ok else '미달'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
