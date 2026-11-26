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
    return meta, "\n".join(chunks)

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
