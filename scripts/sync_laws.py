#!/usr/bin/env python3
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SKIP_PREFIXES = ("predlog-", "nacrt-", "lokalni-", "sudska-")

def parse_act(act_id: str, act_dir: Path) -> tuple[dict | None, str | None]:
    if act_id.startswith(SKIP_PREFIXES) or not act_dir.is_dir():
        return None, None

    readme_file = act_dir / "README.md"
    title = act_id
    in_force = ""
    pis_url = ""
    ordered_files: list[str] = []

    if readme_file.exists():
        lines = readme_file.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines:
            if line.startswith("# "):
                title = line[2:].strip()
                break
        for line in lines[1:8]:
            m_date = re.search(r"latest in force:\s*(\d{4}-\d{2}-\d{2})", line)
            if m_date:
                in_force = m_date.group(1)
            m_url = re.search(r"<(https://www\.pravno-informacioni-sistem\.rs[^>]+)>", line)
            if m_url:
                pis_url = m_url.group(1)
        readme_body = "\n".join(lines)
        ordered_files = re.findall(r"\[[^\]]+\]\(([^)/]+\.md)\)", readme_body)

    if not ordered_files:
        if (act_dir / "tekst.md").exists():
            ordered_files = ["tekst.md"]
        else:
            ordered_files = sorted(
                f.name for f in act_dir.glob("*.md") if f.name != "README.md"
            )

    chunks: list[str] = [f"# {title}\n"]
    if in_force:
        chunks.append(f"*Poslednja verzija na snazi: {in_force}*\n")
    if pis_url:
        chunks.append(f"*Izvor: {pis_url}*\n")
    chunks.append("---\n")

    has_content = False
    for fname in ordered_files:
        fpath = act_dir / fname
        if fpath.is_file():
            text = fpath.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                chunks.append(text + "\n")
                has_content = True

    if not has_content:
        return None, None

    kind = act_id.split("-", 1)[0]
    meta = {
        "id": act_id,
        "title": title,
        "kind": kind,
        "inForce": in_force,
        "file": f"{act_id}.md",
    }
    rendered = "\n".join(chunks)
    if act_id == "ustav":
        rendered = format_ustav(rendered)
    elif act_id == "kodeks-2010-96-69":
        rendered = format_kodeks_sudija(rendered)
    return meta, rendered

_HOMOGLYPHS = str.maketrans("ABCEHKMOPTXYaecopxy", "АВСЕНКМОРТХУаесорху")

def _norm_heading(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip()).translate(_HOMOGLYPHS)

_USTAV_HEADINGS = {
    _norm_heading(h) for h in [
        "7. Судови",
        "Начела судства",
        "Уређење судова",
        "Независност судија",
        "Услови за избор судија",
        "Сталност судијске функције",
        "Непреместивост судија",
        "Имунитет и неспојивост",
        "Председник Врховног суда и председници судова",
        "Високи савет судства",
        "Надлежност Високог савета судства",
        "Састав Високог савета судства",
        "Мандат чланова Високог савета судства и председник и потпредседник Високог савета судства",
        "Брисана је ознака за Одељак 8. и назив Одељка 8. (види Амандман XV - 115/2021-3)",
        "Правно средство против одлуке Високог савета судства",
        "Имунитет чланова Високог савета судства",
        "8. Јавна тужилаштва",
        "Положај",
        "Брисана је ознака за Одељак 9. и назив Одељка 9. (види Амандман XVIII - 115/2021-3)",
        "Одговорност",
        "Обавезна упутства за поступање главног јавног тужиоца и јавних тужилаца",
        "Избор и престанак функције Врховног јавног тужиоца и главног јавног тужиоца",
        "Услови за избор главног јавног тужиоца и јавног тужиоца",
        "Сталност функције јавног тужиоца",
        "Високи савет тужилаштва",
        "Надлежност Високог савета тужилаштва",
        "Састав Високог савета тужилаштва",
        "Мандат чланова Високог савета тужилаштва и председник и потпредседник Високог савета тужилаштва",
        "Правно средство против одлуке Високог савета тужилаштва",
        "Имунитет чланова Високог савета тужилаштва",
        "Састав Уставног суда.",
        "Начин одлучивања у Уставном суду.",
    ]
}

def format_ustav(content: str) -> str:
    if "# Члан 1." in content:
        return content
    parts = content.split("\n---\n", 1)
    if len(parts) != 2:
        return content
    header, body = parts[0].strip(), parts[1].strip()

    # Razdvoji clan 141 i clan 142 koji su u izvornom tekstu spojeni bez praznog reda
    body = body.replace(
        "Војска Србије је под демократском и цивилном контролом.\nО Војсци Србије доноси се закон.",
        "Војска Србије је под демократском и цивилном контролом.\n\nО Војсци Србије доноси се закон."
    )

    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if b.strip()]

    preamble_lines = []
    content_blocks = []
    for b in raw_blocks:
        if b.startswith("Полазећи од државне традиције"):
            preamble_lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        else:
            content_blocks.append(b)

    pending_headings = []
    articles = []
    art_num = 1
    saw_165 = False

    for b in content_blocks:
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        while lines:
            nh = _norm_heading(lines[0])
            if nh in _USTAV_HEADINGS:
                pending_headings.append(lines.pop(0))
            elif nh == _norm_heading("Члан 165а"):
                lines.pop(0)
            else:
                break

        if not lines:
            continue

        if saw_165:
            label = "# Члан 165а."
            saw_165 = False
        else:
            label = f"# Члан {art_num}."
            if art_num == 165:
                saw_165 = True
            art_num += 1

        chunk = []
        if pending_headings:
            chunk.extend(pending_headings)
            pending_headings = []
        chunk.append(label)
        chunk.extend(lines)
        articles.append("\n".join(chunk))

    if len(articles) != 207:
        raise RuntimeError(f"Neocekivan broj clanova Ustava: {len(articles)} (ocekivano 207)")

    out = [header, "---"]
    if preamble_lines:
        out.append("## Преамбула\n" + "\n".join(preamble_lines))
    out.extend(articles)
    return "\n\n".join(out) + "\n"


def format_kodeks_sudija(content: str) -> str:
    if "# Тачка 1." in content:
        return content
    out_lines = []
    for line in content.splitlines():
        s = line.strip()
        m = re.match(r"^([1-7])\.\s+([А-ЯЂЈЉЊЋЏ][А-ЯЂЈЉЊЋЏ\s,]+)$", s)
        if m:
            out_lines.append("")
            out_lines.append(f"# Тачка {m.group(1)}. - {m.group(2).strip()}")
        elif s == "Члан 3.":
            out_lines.append('Одредба Одлуке о изменама ("Сл. гласник РС", бр. 90/2021) — чл. 3:')
        else:
            out_lines.append(line)
    return "\n".join(out_lines).strip() + "\n"


def main() -> None:
    if len(sys.argv) < 2:
        print("Upotreba: sync_laws.py <putanja-do-serbia-law>")
        sys.exit(1)

    src_root = Path(sys.argv[1])
    paths_file = src_root / "registry" / "data" / "paths.json"
    if not paths_file.exists():
        print("Greska: paths.json nije pronadjen.")
        sys.exit(1)

    data = json.loads(paths_file.read_text(encoding="utf-8"))
    paths_map: dict[str, str] = data.get("paths", {})

    out_dir = Path("propisi")
    out_dir.mkdir(parents=True, exist_ok=True)

    valid_files: set[str] = set()
    laws_catalog: list[dict] = []

    for act_id, rel_path in sorted(paths_map.items()):
        meta, content = parse_act(act_id, src_root / rel_path)
        if meta and content:
            target = out_dir / meta["file"]
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                target.write_text(content, encoding="utf-8")
            valid_files.add(meta["file"])
            laws_catalog.append(meta)

    for existing in out_dir.glob("*.md"):
        if existing.name not in valid_files:
            existing.unlink()

    manifest = {
        "schemaVersion": 1,
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "totalLaws": len(laws_catalog),
        "primaryBaseUrl": "https://raw.githubusercontent.com/opcode-dev/propisi/main/propisi",
        "fallbackSources": [
            {
                "type": "api",
                "url": "https://global-law.lexifina.com/v1/search_law"
            },
            {
                "type": "github_raw",
                "url": "https://raw.githubusercontent.com/lexifina/serbia-law/main"
            }
        ],
        "laws": laws_catalog,
    }

    Path("sources.json").write_text(
        json.dumps(manifest, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"Sinhronizovano ukupno {len(laws_catalog)} propisa.")

if __name__ == "__main__":
    main()
