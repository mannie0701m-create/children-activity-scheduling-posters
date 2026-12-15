#!/usr/bin/env python3
"""只读核对 CURRENT_DELIVERY.json、正式排期和两套 PNG。Python 3.9+，无网络操作。"""
import argparse
import csv
import hashlib
import json
import re
import struct
import sys
import unicodedata
import zlib
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

LIMIT = 1_000_000
SECTIONS = {"O": "01-", "L": "02-", "Q": "03-"}
REQUIRED = "场次 日期 时间 地点 类型 适龄 老师 课时或费用 双语长版 长版状态 预约方图 方图状态".split()


def inside(base, name):
    """即使入口使用绝对路径，也只读取指定目录内的文件。"""
    path = (base / name).resolve()
    if base not in path.parents:
        raise ValueError(f"路径超出 {base} 或指向目录本身：{name}")
    return path


def normalized(value):
    value = unicodedata.normalize("NFKC", value).lower().replace("+", "与")
    return re.sub(r"[^\w.]", "", value)


def age_key(value):
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"[～~–—-]", "至", re.sub(r"岁|\s", "", value))


CARD_KEYS = "场次 日期 时间 地点 类型 主题 适龄 老师 课时或费用 预约方图 双语长版 课种参考".split()


def load_reference(root, week):
    """仅采用当前周独立核过的对应表。没有记录时退回人工匹配。"""
    stamp = "-".join(date.fromisoformat(day).strftime("%Y%m%d") for day in week.split("/"))
    target = inside(root, f"每周课程执行/银豹核对/{stamp}.csv")
    if not target.exists():
        return None
    result = {}
    with target.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if set(CARD_KEYS) - set(rows.fieldnames or []) or len(set(rows.fieldnames)) != len(rows.fieldnames):
            raise ValueError("银豹核对表缺列或列名重复，请核对表头")
        for row in rows:
            record = {key: (row[key] or "").strip() for key in CARD_KEYS}
            sid = record["场次"]
            if (sid in result or None in row
                    or any(not v for k, v in record.items() if k != "主题")):
                raise ValueError(f"银豹核对表第 {rows.line_num} 行有空值、重复场次或多余列")
            result[sid] = record
    return result


def check_schedule(path, week, images, errors, reference=None):
    start, end = map(date.fromisoformat, week.split("/"))
    if start.weekday() != 0 or end - start != timedelta(days=6):
        raise ValueError(f"入口周次应为周一至周日：{week}")
    days = {(d.month, d.day): d for d in (start + timedelta(days=i) for i in range(7))}
    seen, used, lines = set(), {}, []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        missing = set(REQUIRED) - set(reader.fieldnames or [])
        if missing or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"排期格式不兼容，检查重复表头和缺少的列：{sorted(missing)}")
        for raw in reader:
            row = {key: (v or "").strip() for key, v in raw.items() if key}
            sid = row["场次"]
            label = f"排期第 {reader.line_num} 行 {sid}"
            empty = [key for key in REQUIRED if not row[key]]
            if empty or None in raw:
                errors.append(f"{label} 空字段 {empty} 或列数异常")
            if sid in seen:
                errors.append(f"{label} 场次重复")
            seen.add(sid)
            linked = reference.get(sid) if reference is not None else None
            if linked:
                for key in CARD_KEYS:
                    if key != "课种参考" and row.get(key, "") != linked[key]:
                        errors.append(f"{label} {key} 为 {row.get(key)}，当周银豹核对表为 {linked[key]}")
            m = re.fullmatch(r"(?:(\d{4})[-/年])?(\d{1,2})[/月-](\d{1,2})日?\s*(?:周|星期)([一二三四五六日天])", row["日期"])
            day = days.get((int(m[2]), int(m[3]))) if m else None
            if not day or (m[1] and int(m[1]) != day.year) or m[4].replace("天", "日") != "一二三四五六日"[day.weekday()]:
                errors.append(f"{label} 日期或星期与本周不符：{row['日期']}")

            m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)\s*[-–—~～至]\s*([01]?\d|2[0-3]):([0-5]\d)", row["时间"])
            minutes = (int(m[3]) - int(m[1])) * 60 + int(m[4]) - int(m[2]) if m else 0
            stated = re.search(r"(\d+)\s*分钟", row["课时或费用"])
            if minutes <= 0 or (stated and int(stated[1]) != minutes):
                errors.append(f"{label} 时段或时长有误：{row['时间']} {row['课时或费用']}")

            # 无单独主题的课用课程类型。长版可跨龄合并，同龄方图可跨场次复用。
            theme = row.get("主题") or row["类型"]
            age = age_key(row["适龄"])
            for prefix, key, status in (("Q", "预约方图", "方图状态"), ("L", "双语长版", "长版状态")):
                code = row[key]
                if row[status] != "可取用" or not code.startswith(prefix) or code not in images:
                    errors.append(f"{label} {key} {code} 缺失、类别错误或未确认可取用")
                    continue
                group = (normalized(theme), normalized(row["类型"]), age if prefix == "Q" else "")
                if used.setdefault(code, group) != group:
                    errors.append(f"{label} {code} 复用时主题、课种或方图年龄不一致")
                stem = Path(images[code]["file"]).stem
                if normalized(theme) not in normalized(stem):
                    errors.append(f"{label} {code} 文件名与课程「{theme}」不符")
                age_tag = re.search(r"(\d+(?:\.\d+)?(?:岁|个月)?[至～~–-](?:未满)?\d+(?:\.\d+)?岁)", stem)
                if prefix == "Q" and not age_tag and normalized(age) not in normalized(age_key(stem)):
                    errors.append(f"{label} {code} 方图文件名未标明对应适龄")
                if age_tag and age_key(age_tag[1]) != age:
                    errors.append(f"{label} {code} 文件名分龄与 {row['适龄']} 不符")
            course = row["类型"] + (f"《{row['主题']}》" if row.get("主题") else "")
            extra = f" | 课种参考 {linked['课种参考']}" if linked else ""
            lines.append(f"{sid} → {row['预约方图']} → {row['双语长版']} | {row['日期']} {row['时间']} "
                         f"({minutes}分钟) {course} {row['适龄']} {row['老师']} {row['课时或费用']} {row['地点']}{extra}")
    if reference is not None and set(reference) != seen:
        errors.append(f"排期与银豹核对表的场次不同：{sorted(set(reference) ^ seen)}")
    if not lines:
        errors.append("排期为空")
    expected = set(used) | {"O01", "O02"}
    if set(images) != expected:
        errors.append(f"排期及中英文总览与图片清单不一致：{sorted(set(images) ^ expected)}")
    return lines


def compare(label, record, errors, **expected):
    for key, wanted in expected.items():
        if record.get(key) != wanted:
            errors.append(f"{label} {key} 记录为 {record.get(key)!r}，核验应为 {wanted!r}")


def check_png(path, image, version, errors):
    data = path.read_bytes()
    if version == "website" and len(data) >= LIMIT:
        errors.append(f"{path.name} 网站版 {len(data):,} 字节，必须小于 {LIMIT:,}")
    if (data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" or len(data) < 45
            or zlib.crc32(data[12:29]) != int.from_bytes(data[29:33], "big")
            or not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")):
        raise ValueError(f"{path} 不是完整的 PNG")
    pos, payload = 8, 0
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError(f"{path.name} PNG 数据块被截断")
        size, tag = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or zlib.crc32(data[pos+4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError(f"{path.name} PNG 数据块校验失败")
        if tag == b"IDAT":
            payload += size
        if tag == b"IEND" and (size or end + 4 != len(data)):
            raise ValueError(f"{path.name} PNG 结束块异常")
        pos = end + 4
    if not payload:
        raise ValueError(f"{path.name} 缺少 PNG 图像数据")
    width, height = struct.unpack(">II", data[16:24])
    if width != 1080 or (height != width if image["id"][0] == "Q" else height <= width):
        raise ValueError(f"{path.name} 画幅异常 {width}×{height}")
    mode = {2: "RGB", 3: "P"}.get(data[25])
    if not mode or (version == "highres" and mode != "RGB"):
        errors.append(f"{path.name} PNG 色彩模式有误")
    if Image is not None:
        try:
            with Image.open(BytesIO(data), formats=["PNG"]) as opened:
                opened.verify()
            with Image.open(BytesIO(data), formats=["PNG"]) as opened:
                opened.load()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, struct.error) as exc:
            raise ValueError(f"{path.name} 无法完整解码") from exc
    actual = dict(pixels=[width, height], mode=mode, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    compare(path.name, image, errors, **{f"{version}_{k}": v for k, v in actual.items()})
    return len(data), (width, height)


def check_images(folder, upload, images, errors):
    paths, peak = set(), 0
    for code, image in images.items():
        compare(code, image, errors, status="ready")
        high = inside(folder, image["file"])
        web = inside(folder, image["website_file"])
        rel = high.relative_to(folder)
        if (len(rel.parts) != 2 or not rel.parts[0].startswith(SECTIONS[code[0]])
                or not high.name.startswith(code + "-") or high.suffix.lower() != ".png"
                or web != upload / rel):
            errors.append(f"{code} 正式版路径、编号或网站版对应路径有误")
            continue
        paths.update((high, web))
        try:
            _, size = check_png(high, image, "highres", errors)
            count, web_size = check_png(web, image, "website", errors)
            peak = max(peak, count)
            if size != web_size:
                errors.append(f"{code} 两个版本尺寸不一致")
        except (OSError, ValueError) as exc:
            errors.append(f"{code} {exc}")
    actual = {p for p in folder.rglob("*") if p.suffix.lower() == ".png"
              and not p.relative_to(folder).parts[0].startswith("04-") and p.is_file()}
    for path in sorted(actual ^ paths):
        errors.append(f"{'未登记' if path in actual else '缺失'} PNG：{path.relative_to(folder)}")
    return peak


def audit(root, details=False):
    errors = []
    current = json.loads(inside(root, "CURRENT_DELIVERY.json").read_text(encoding="utf-8-sig"))
    folder = inside(root, current["delivery_dir"])
    if not folder.is_dir():
        raise ValueError("交付目录不存在")

    def entry(name):
        path = Path(name)
        return inside(folder, root / path if path.parts[:1] == (folder.name,) else path)

    upload = entry(current["upload_dir"])
    if upload.parent != folder or not upload.name.startswith("05-") or not upload.is_dir():
        raise ValueError("网站版路径无效")
    report = json.loads(entry(current["verification"]).read_text(encoding="utf-8-sig"))
    if not isinstance(report.get("images"), list):
        raise ValueError("核对记录格式不兼容，需包含 images 数组")
    csv_path = entry(current.get("schedule_csv") or current["confirmed_schedule"])
    for source in (current, report):
        for key in ("schedule_csv", "confirmed_schedule"):
            if key in source and entry(source[key]) != csv_path:
                errors.append(f"{key} 未指向同一份排期")
    images = {}
    for image in report["images"]:
        code = image["id"]
        if not re.fullmatch(r"[OLQ]\d+[A-Z]*", code) or code in images:
            raise ValueError(f"图片编号无效或重复：{code}")
        images[code] = image
    reference = load_reference(root, current["week"])
    lines = check_schedule(csv_path, current["week"], images, errors, reference)
    peak = check_images(folder, upload, images, errors)
    n = len(images)
    longs = sum(i.startswith("L") for i in images)
    squares = sum(i.startswith("Q") for i in images)
    common = dict(week=current["week"], status="ready", sessions=len(lines), designs=n,
                  overview_designs=2, long_designs=longs, square_designs=squares,
                  ready_designs=n, pending_designs=0, pending_ids=[])
    compare("当前入口", current, errors, **common, planned_designs=n, png_files=n, upload_png_files=n,
            png_files_total_including_upload=2*n, upload_format="PNG",
            upload_limit_bytes_exclusive=LIMIT, upload_max_bytes=peak)
    compare("图片核对", report, errors, **common, designs_planned=n, highres_files=n, website_files=n,
            website_limit_exclusive_bytes=LIMIT, max_website_bytes=peak)
    if errors:
        raise ValueError("\n".join(errors))
    print(f"{current['week']} 本地核验通过 | {len(lines)} 场，{n} 款（总览 2、长版 {longs}、方图 {squares}）"
          f" | 正式及网站版各 {n} 张 PNG，网站版最大 {peak:,} 字节")
    if reference is None:
        print("未找到当周独立核对表，只检查排期与图片清单。请逐场人工确认同主题分图和课种。")
    else:
        print(f"与当周独立记录核对一致，涉及 {len(set(a['课种参考'] for a in reference.values()))} 个课种参考。")
    if Image is None:
        print("已核对 PNG 结构和散列。未安装 Pillow，未完整解码，交付前请另行验证。")
    else:
        print("两套 PNG 已完整解码。")
    print("未连接银豹，须人工核对课程、课卡和排课目标及图中文字。")
    if details:
        print("本地候选清单（场次 → 方图 → 长版）")
        print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd(),
                        help="含 CURRENT_DELIVERY.json 的项目根目录，默认取当前目录")
    parser.add_argument("--details", action="store_true",
                        help="显示本地逐场安排或具体错误，可能包含姓名、地址、价格和路径")
    args = parser.parse_args()
    try:
        audit(args.project.expanduser().resolve(), args.details)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, csv.Error) as exc:
        if args.details:
            sys.exit(f"本地核验未通过，请先复核以下项目。\n{exc}")
        sys.exit("核验未通过。请在本地添加 --details 查看具体问题，并核对交付记录格式。")
