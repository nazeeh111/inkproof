"""Validate arithmetic and paired counts against the separately rerun witnesses."""

import json
from pathlib import Path


def read(name):
    return json.loads(Path(name + ".json").read_text())


verified = read("verified")
for variant, file in [("original", "replay"), ("sign", "combined")]:
    main = read(file)
    reproduced = verified["stats"][variant]
    print(variant, len(reproduced), "pages")
    assert set(main["by_page"]) == set(reproduced)
    for k, v in main["by_page"].items():
        if reproduced[k] != v:
            print(
                "disagreement",
                k,
                {
                    key: (v[key], reproduced[k].get(key))
                    for key in v
                    if v[key] != reproduced[k].get(key)
                },
            )
    expected = main["summary"]["all"]
    for key in expected:
        assert expected[key] == sum(s[key] for s in reproduced.values()), (
            variant,
            key,
            expected[key],
            sum(s[key] for s in reproduced.values()),
        )
    assert (
        expected["improved"] - expected["regressed"]
        == expected["atlas_wrong"] - expected["rerank_wrong"]
    )
    events = verified["events"][variant]
    assert (
        sum(events.get(k, 0) for k in ["missing_donors", "unstable", "atlas", "alternative"])
        == expected["reordered_marks"]
    )
    assert events["replayed"] == expected["reordered_marks"] - events.get("missing_donors", 0)
    if variant == "original":
        evidence = read("source_check")
        assert events["alternative"] == evidence["all"]["source_stable"]
        assert events["alternative_corrected"] == evidence["corrected"]["source_stable"]
        assert events.get("alternative_still_wrong", 0) == evidence["still_wrong"]["source_stable"]
    print("reproduced", events)
