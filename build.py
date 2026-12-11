"""배포용 exe와 zip을 만든다.

    python -m pip install pyinstaller
    python build.py

결과:
    dist/ER-Route-Picker.exe                 ← 실행 파일 하나 (깃허브 Release에 올리기 좋음)
    dist/ER-Route-Picker-v<버전>.zip          ← 친구에게 보낼 zip
        └ ER 장인 루트 검색기/
            ├ ER 장인 루트 검색기.exe
            └ 사용법.txt
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.appicon import make_ico, render  # noqa: E402
from src.service import APP_NAME, APP_VERSION  # noqa: E402

DIST = ROOT / "dist"
BUILD = ROOT / "build"
EXE_NAME = "ER-Route-Picker"


def write_icons():
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets" / "icon.ico").write_bytes(make_ico())
    (ROOT / "assets" / "icon.png").write_bytes(render(256))
    print("· 아이콘 생성")


def write_version_file() -> Path:
    nums = [int(x) for x in APP_VERSION.split(".")] + [0]
    ver = tuple(nums[:4])
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={ver}, prodvers={ver}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041204B0', [
      StringStruct('FileDescription', '{APP_NAME}'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('ProductVersion', '{APP_VERSION}'),
      StringStruct('OriginalFilename', '{EXE_NAME}.exe'),
      StringStruct('LegalCopyright', 'MIT License')])]),
    VarFileInfo([VarStruct('Translation', [0x0412, 1200])])
  ]
)
"""
    BUILD.mkdir(exist_ok=True)
    path = BUILD / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


def build_exe(version_file: Path) -> Path:
    print("· PyInstaller 빌드 (1~2분 걸려요)")
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed",
        "--name", EXE_NAME,
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--version-file", str(version_file),
        "--distpath", str(DIST), "--workpath", str(BUILD), "--specpath", str(BUILD),
        str(ROOT / "gui.pyw"),
    ], check=True, cwd=ROOT)
    return DIST / f"{EXE_NAME}.exe"


def package(exe: Path) -> Path:
    zip_path = DIST / f"{EXE_NAME}-v{APP_VERSION}.zip"
    folder = APP_NAME
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, f"{folder}/{APP_NAME}.exe")
        guide = (ROOT / "packaging" / "사용법.txt").read_text(encoding="utf-8")
        # 메모장에서 한글이 깨지지 않도록 BOM + 윈도우 줄바꿈
        z.writestr(f"{folder}/사용법.txt", "﻿" + guide.replace("\n", "\r\n"))
    print(f"· zip 생성: {zip_path.name}")
    return zip_path


def main():
    write_icons()
    exe = build_exe(write_version_file())
    package(exe)
    shutil.rmtree(BUILD, ignore_errors=True)
    print(f"\n완료!  {exe.relative_to(ROOT)}  ({exe.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
