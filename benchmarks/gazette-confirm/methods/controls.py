"""Use real observations and in-memory negative controls. Never rewrite sample files."""
from io import BytesIO
from unittest.mock import patch
import gzip
import csv

from PIL import Image, PngImagePlugin

from audit import check, blind_check, collision
from references import ROOT, previous, records
from sample import overlap, require, apportion


def must_fail(name, fn, reason):
    try:
        fn()
    except ValueError as e:
        require(str(e)==reason, f"Unexpected rejection {name}")
        print("Rejected",name)
    else:
        raise AssertionError(f"Control error: {name}")


def main():
    from audit import records as raw_records
    items=records(ROOT/"blind/inputs.jsonl")
    labels=records(ROOT/"sealed/labels.jsonl")
    entry,ref=items[0],labels[0]
    raw=(ROOT/"blind"/entry["image"]).read_bytes()
    blind_check(entry,ref,raw)
    must_fail("answer leakage", lambda:blind_check(dict(entry,mark=ref["mark"]),ref,raw),
              "Non-blind entry")
    must_fail("modified digit count",
              lambda:blind_check(dict(entry,n_digits=entry["n_digits"]+1),ref,raw),
              "Non-blind entry")
    must_fail("foreign crop",
              lambda:blind_check(entry,ref,(ROOT/"blind"/items[1]["image"]).read_bytes()),
              "PNG identity")
    with Image.open(BytesIO(raw)) as im:
        tag=PngImagePlugin.PngInfo()
        tag.add_text("validation","metadata rejection control")
        buf=BytesIO()
        im.save(buf,format="PNG",pnginfo=tag)
    import hashlib
    data=buf.getvalue()
    shadow=dict(ref,png_sha256=hashlib.sha256(data).hexdigest())
    must_fail("metadata in an otherwise valid PNG",
              lambda:blind_check(entry,shadow,data),"PNG format or metadata")

    def remove_one(path):
        xs=raw_records(path)
        if path.name=="inputs.jsonl":
            xs.pop()
        return xs

    with patch("audit.records",remove_one):
        must_fail("missing member of primary sample",check,"Primary roster was screened")

    old=previous()
    tested=False
    with gzip.open(ROOT/"sealed/frame.tsv.gz","rt") as fh:
        for row in csv.DictReader(fh,delimiter="\t"):
            if row["status"]=="earlier_intersection":
                b=list(map(int,row["box"].split(",")))
                target=old[row["hits"].split(",")[0]]["box"]
                require(overlap(b,target) and collision(b,target),"Missed intersection")
                tested=True
                break
    require(tested,"No source intersection control available")
    require(apportion(100,100,60)=={"seen":20,"new":40},"Stratum preference")
    require(apportion(1,10000,32)=={"seen":1,"new":31},"Positive stratum coverage")
    require(apportion(500,0,90)=={"seen":90,"new":0},"Single-stratum population")
    check()


if __name__=="__main__":
    main()
