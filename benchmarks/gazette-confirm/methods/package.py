"""Assemble a compact deterministic local archive. No external distribution."""
from io import BytesIO
import re
import zipfile

from references import ROOT,digest
from sample import require
from lock import check_or_write,seal

NAME="gazette-confirm"


def package():
    names=["PROTOCOL.md","README.md","NOTICE.md","requirements.txt",
           "BEFORE_SAMPLE.sha256","BLIND.sha256","DRAW.sha256","OBSERVED.sha256"]
    for directory in ("blind","methods","sealed"):
        for f in (ROOT/directory).rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts and not f.name.startswith("."):
                require(not f.is_symlink(),"Symlink in package")
                names.append(f.relative_to(ROOT).as_posix())
    for rel in names:
        if rel.endswith(".md"):
            rel_root=(ROOT/rel).parent
            for link in re.findall(r"\]\(([^)]+)\)",(ROOT/rel).read_text()):
                if not link.startswith("https://"):
                    target=(rel_root/link).resolve()
                    require(target.is_relative_to(ROOT) and target.relative_to(ROOT).as_posix() in names,
                            "Unpackaged link in "+rel)
    inventory=seal("INVENTORY.sha256",names,True)
    names.append("INVENTORY.sha256")
    buf=BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for rel in sorted(names):
            member=zipfile.ZipInfo(NAME+"/"+rel,(2026,12,20,0,0,0))
            member.create_system=3
            member.external_attr=0o100644<<16
            member.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(member,(ROOT/rel).read_bytes(),compresslevel=7)
    data=buf.getvalue()
    with zipfile.ZipFile(BytesIO(data)) as archive:
        require(archive.testzip() is None and len(archive.namelist())==len(names),"ZIP structure")
        for rel in names:
            require(archive.read(NAME+"/"+rel)==(ROOT/rel).read_bytes(),"ZIP difference")
    check_or_write("reports/gazette-confirm.zip", data, True)
    print("Inventory",inventory)
    print("Archive", digest(data))


if __name__=="__main__":
    package()
