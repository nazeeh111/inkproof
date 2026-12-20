"""Numerical and event-log interoperability across an offline JS client and Python."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from inkproof.spotcheck import Checkpoints, SpotCheck

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(
    not NODE, reason="Install Node to cross-check the offline implementation"
)


def javascript(script, data):
    code = (
        "const lib=require('./src/inkproof/web/spotcheck.js'); const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'));\n"
        + script
    )
    return json.loads(
        subprocess.check_output([NODE, "-e", code], cwd=ROOT, input=json.dumps(data).encode())
    )


def test_plans_match():
    tests = [
        (n, b, min(38, n)) for n in [11, 40, 50, 182, 874, 1402, 4000] for b in [0, n // 20, n // 3]
    ]
    js = javascript(
        """
        console.log(JSON.stringify(data.map(([n,b,k])=>{
            const plan=lib.schedule(n,b);
            return Array.from({length:k+1},(_,i)=>plan.at(i));
        })));
    """,
        tests,
    )
    for (n, b, j), times in zip(tests, js, strict=True):
        c = Checkpoints(n, b)
        assert times == [c[k] for k in range(j + 1)]


def test_js_replay_and_eligibility():
    gen = random.Random(785)
    tests = []
    for i in range(64):
        page = dict(
            page=7,
            sha256="abc",
            claims_sha256="def",
            words=[dict(text="X", id=str(k), mode="number") for k in range(64)],
        )
        report = {
            "source": {"sha256": "123"},
            "pages": [page],
            "reviews": [dict(action="keep", page=7, id="2", text="X")],
        }
        s = SpotCheck.start(report, i % 21, exclude_reviewed=i % 2 == 1)
        for _ in range(i):
            if s.passed:
                break
            if gen.randrange(2):
                event = s.target(*gen.choice(s.queue))
            else:
                event = s.draw()
            if gen.random() < 0.05:
                break
            s.judge(7, event["id"], gen.choice(["match", "match", "error", "unclear"]))
            for issue in list(s.issues()):
                if issue["label"] == "unclear" and gen.random() < 0.19:
                    s.resolve(7, issue["id"], gen.choice(["match", "error"]))
        tests.append([report, s.status()])
    observed = javascript(
        "console.log(JSON.stringify(data.map(([r])=>lib.resume(r).status())));", tests
    )
    assert observed == [status for r, status in tests]


def test_refuse_reused_index():
    out = javascript(
        """
    const r={pages:[{page:1,sha256:'a',claims_sha256:'b',words:[{id:'1'},{id:'2'},{id:'3'}]}],source:{sha256:'c'},reviews:[]};
    const q=lib.start(r,0,'all'),e=q.reserve({page:1,id:'1'});
    q.judge(e,'error');
    r.spotcheck.events.push(e);
    let rejected=false;
    try{lib.resume(r)}catch(_){rejected=true}
    console.log(JSON.stringify(rejected));
    """,
        [],
    )
    assert out is True
