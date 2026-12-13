"""Adds the Mac files of a release to its latest.json (read by the app's update button, tunebox/updater.py).

    python3 mac/manifest.py <latest.json> <owner/repo> <tag> <folder with the .zip files>
        "mac-arm64" / "mac-x64": the zipped app of that architecture ({url, size, sha256}, like "windows"),
        plus "dmg" (the first-install file) for the download page.
    python3 mac/manifest.py --notes <tag>
        the Mac section for the release notes (Korean), printed.
"""
import hashlib
import json
import os
import sys

MARK = "<!-- mac -->"
ARCHES = {"mac-arm64": "apple-silicon", "mac-x64": "intel"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def notes(tag):
    v = tag.lstrip("v")
    base = f"YouTube-Enhancer-{v}-mac"
    return f"""

{MARK}
### Mac
- Apple Silicon(M1 이후) Mac: `{base}-apple-silicon.dmg`
- Intel Mac: `{base}-intel.dmg`

dmg를 열고 YouTube Enhancer를 Applications 폴더로 끌어 놓으면 설치됩니다. Apple 개발자 서명이 없어서 처음 열 때만 **시스템 설정 → 개인정보 보호 및 보안 → 그래도 열기**를 눌러 주세요.
터미널에서 `curl -fsSL https://github.com/irene1man0428/tunebox/releases/latest/download/install-mac.sh | bash` 로 설치하면 이 단계 없이 바로 열립니다.
"""


def main(argv):
    if argv[1] == "--notes":
        sys.stdout.write(notes(argv[2]))
        return
    path, repo, tag, folder = argv[1:5]
    version = tag.lstrip("v")
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if str(data.get("version")) != version:
        raise SystemExit(f"latest.json is for {data.get('version')}, not {version}")
    base = f"https://github.com/{repo}/releases/download/{tag}"
    for key, label in ARCHES.items():
        name = f"YouTube-Enhancer-{version}-mac-{label}.zip"
        zpath = os.path.join(folder, name)
        if not os.path.isfile(zpath):
            raise SystemExit(f"missing {name}")
        data[key] = {"url": f"{base}/{name}", "size": os.path.getsize(zpath), "sha256": sha256(zpath),
                     "dmg": f"{base}/{name[:-4]}.dmg"}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    print(json.dumps({k: data[k] for k in ARCHES}, indent=2))


if __name__ == "__main__":
    main(sys.argv)
