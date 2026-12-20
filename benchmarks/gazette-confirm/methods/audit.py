"""Check anonymous inputs, first-order weights, exclusions and observations offline."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
import gzip
import hmac
from io import BytesIO
from pathlib import Path
import re

from PIL import Image

from finalize import finish
from references import ROOT, originals, previous, records, digest
from sample import require, PILOT
from prepare import build


def collision(a,b):
    return not (a[0]>=b[2] or a[2]<=b[0] or a[1]>=b[3] or a[3]<=b[1])


def selected_again(seed,group,keys,take):
    """Independent implementation of the committed bounded shuffled prefix."""
    bag=sorted(keys)
    out=set()
    for i in range(take):
        n=len(bag)-i
        attempt=0
        while True:
            b=hmac.digest(seed,f"selection:{group}|{i}:{attempt}".encode(),"sha256")
            rand=int.from_bytes(b,"big")
            if rand < (1<<256)//n*n:
                break
            attempt+=1
        offset=i+rand%n
        out.add(bag[offset])
        bag[offset]=bag[i]
    return out


def frame_audit(seed, prior, available):
    by_image=defaultdict(list)
    for k,r in prior.items():
        by_image[k.split("/")[0]].append((k,r["box"]))
    with gzip.open(ROOT/"sealed/frame.tsv.gz","rt",encoding="ascii") as fh:
        rows=list(csv.DictReader(fh,delimiter="\t"))
    require(len(rows)==len({r["key"] for r in rows})==6554,"Reference population")
    population=defaultdict(list)
    marked={}
    for r in rows:
        key=r["key"]
        scan=key.split("/")[0]
        require(scan!=PILOT and int(scan[:4])<1926,"Pilot or year leak")
        box=list(map(int,r["box"].split(",")))
        hits=sorted(k for k,b in by_image.get(scan,[]) if collision(box,b))
        require(r["hits"]==",".join(hits),"Intersection ledger")
        if key in prior:
            require(prior[key]["box"]==box,"Original rectangle changed")
            reason="earlier_draw"
        elif hits:
            reason="earlier_intersection"
        elif scan not in available:
            reason="scan_unavailable"
        else:
            require(r["status"] in {"sample","not_drawn"},"Eligible member excluded")
            s="seen" if scan in by_image else "new"
            require(s==r["stratum"],"Source stratum")
            population[s].append(key)
            continue
        require((r["status"],r["pi_num"],r["pi_den"],r["id"])==(reason,"0","1",""),
                "Invalid exclusion")
    require(sum(r["status"]=="earlier_draw" for r in rows)==len(prior),"Missing prior position")
    N={s:len(population[s]) for s in ("new","seen")}
    target=min(sum(N.values()),600)
    if all(N.values()):
        lower=max(1,target-N["seen"])
        upper=min(N["new"],target-1)
        ratio=target*2*N["new"]/(2*N["new"]+N["seen"])
        n_new=max(lower,min(upper,int(ratio+0.5)))
    else:
        n_new=min(target,N["new"])
    ns={"new":n_new,"seen":target-n_new}
    intended=set()
    for s in ns:
        intended.update(selected_again(seed,s,population[s],ns[s]))
    for r in rows:
        if r["status"] not in {"sample","not_drawn"}:
            continue
        k=r["key"]
        s=r["stratum"]
        require((int(r["pi_num"]),int(r["pi_den"]))==(ns[s],N[s]),"Inclusion probability")
        require((k in intended)==(r["status"]=="sample"),"Incorrect draw")
        if k in intended:
            ident=hmac.digest(seed,("anonymous|"+k).encode(),"sha256")[:16].hex()
            require(ident==r["id"] and ident not in marked,"ID derivation")
            marked[ident]=r
        else:
            require(r["id"]=="","ID given to unsampled field")
    require(len(intended)==len(marked)==target,"Missing selected positions")
    return marked


def blind_check(entry, ref, data):
    key=ref["id"]
    require(re.fullmatch("[0-9a-f]{32}",key),"ID format")
    require(entry=={"id":key,"image":"images/"+key+".png","n_digits":ref["n_digits"]},
            "Non-blind entry")
    require(digest(data)==ref["png_sha256"],"PNG identity")
    with Image.open(BytesIO(data)) as image:
        require(image.format=="PNG" and image.mode=="L" and not image.info,"PNG format or metadata")
        require(image.size==(ref["width"],ref["height"]),"PNG size")
        require(digest(image.tobytes())==ref["pixels_sha256"],"Rendered pixels")


def check():
    finish()
    seed=bytes.fromhex((ROOT/"sealed/seed.hex").read_text().strip())
    earlier=previous()
    available={s["scan"] for s in originals()["scans"]}
    marked=frame_audit(seed,earlier,available)
    entries=records(ROOT/"blind/inputs.jsonl")
    refs=records(ROOT/"sealed/labels.jsonl")
    require(len(marked)==len(entries)==len(refs),"Primary roster was screened")
    require([x["id"] for x in entries]==sorted(marked),"Primary ordering or missing ID")
    expected={"inputs.jsonl"}
    scale=defaultdict(set)
    for entry,r in zip(entries,refs):
        key=entry["id"]
        original=marked[key]
        require(original["key"]==r["key"] and original["box"]==",".join(map(str,r["box"])),
                "Source identity or rectangle")
        require(not r["hits"] and r["key"] not in earlier,"Prior contamination")
        require((r["weight_den"],r["weight_num"])==(int(original["pi_num"]),int(original["pi_den"])),
                "Inverse probability weight")
        s=r["label"]
        require(re.fullmatch(r"[0-9]+(?:[.,·][0-9]+)?",s),"Non-numeric label")
        digits="".join(x for x in s if "0"<=x<="9")
        site=next((i for i,x in enumerate(s) if x in ".,·"),0)
        require(2<=len(digits)<=6 and len(digits)==r["n_digits"] and digits==r["digits"] and
                site==r["mark"],"Gap or digit count")
        visual=r["observation"].replace(",",".").replace("·",".")
        accept=visual==s.replace(",",".").replace("·",".") and not set(r["flags"])-{"e","r"}
        require(r["screened"]==accept,"Screen application")
        expected.add("images/"+key+".png")
        data=(ROOT/"blind/images"/(key+".png")).read_bytes()
        blind_check(entry,r,data)
        scale[r["scan"],len(digits)].add((r["width"],r["height"]))
    got={str(p.relative_to(ROOT/"blind")) for p in (ROOT/"blind").rglob("*") if p.is_file()}
    require(got==expected,"Unexpected anonymous files")
    require(all(len(s)==1 for s in scale.values()),"Inconsistent apertures")
    print("Verified inclusion probabilities, all exclusions, anonymous pixels and every observation.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,help="Also replay from the public ZIP and pinned source JPEGs")
    p.add_argument("--prior",type=Path,help="Optional path to earlier panel for direct comparison")
    args=p.parse_args()
    if args.cache:
        build(args.cache,prior=args.prior)
    check()
