"""Record shuffled visual responses. This module never opens any label file."""
from argparse import ArgumentParser

from references import ROOT,digest,records
from sample import TOKENS, require
from lock import check_or_write,seal,verify


def parse(txt,n):
    words = txt.split()
    require(len(words)==n, "Check slot count")
    for i,token in enumerate(words,1):
        m = TOKENS.fullmatch(token)
        require(m is not None, f"Invalid token at slot {i}")
        flags = m[2] or ""
        require(len(set(flags))==len(flags), f"Repeated flag at slot {i}")
    return words


def file_name(i):
    return f"sealed/readings/{i:02}.txt"


def record(index,text):
    verify("DRAW.sha256")
    sheets = records(ROOT/"sealed/sheets.jsonl")
    require(1<=index<=len(sheets),"No such sheet")
    info = sheets[index-1]
    require(info["sheet"]==index,"Sheet number")
    require(digest((ROOT/f"readback/{index:02}.png").read_bytes())==info["sha256"],
            "Sheet bytes changed")
    words = parse(text, info["slots"])
    data = "".join(" ".join(words[k:k+3])+"\n" for k in range(0,len(words),3))
    check_or_write(file_name(index),data,True)
    print(f"Observation {index:02}",digest(data.encode()))


def finish():
    verify("DRAW.sha256")
    refs = records(ROOT/"sealed/sheets.jsonl")
    paths = ["DRAW.sha256","methods/observe.py"]
    for i,r in enumerate(refs,1):
        require(digest((ROOT/f"readback/{i:02}.png").read_bytes())==r["sha256"], "Sheet changed")
        path = file_name(i)
        parse((ROOT/path).read_text(),r["slots"])
        paths.append(path)
    print("Observed",seal("OBSERVED.sha256",paths,True))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("action",help="One-based sheet index or finish")
    p.add_argument("text",nargs="?")
    args=p.parse_args()
    if args.action=="finish":
        finish()
    else:
        record(int(args.action),args.text)
