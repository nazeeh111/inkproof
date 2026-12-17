
import pytest

from inkproof.intervention import transfer_test
from inkproof.raster import ASSETS


def test_flag_follows_only_the_swapped_pixels():
    path = ASSETS.parent / "demo"
    result = transfer_test(path / "relay.png", path / "claims.json", "r3c2", "r5c2")
    assert result["different_pixels"] == 46
    assert [r["changed_pixels"] for r in result["conditions"]] == [0, 46, 46, 92]
    assert [r["summary"]["flag"] for r in result["conditions"]] == [1, 0, 2, 1]
    assert len({r["raster_sha256"] for r in result["conditions"]}) == 4
    assert result["conditions"][-1]["observations"][1]["proposal"] == ".147"
    assert result["conditions"][-1]["observations"][0]["proposal"] == "147"
    with pytest.raises(ValueError):
        transfer_test(path / "relay.png", path / "claims.json", "r3c2", "r3c2")
