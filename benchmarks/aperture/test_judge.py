"""No model calls. Exercise the single-claim Jev bridge and interrupted slices."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import nullcontext, redirect_stdout
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

import judge
from PIL import Image


class TestJudge(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(state.cleanup)
        self.d = Path(state.name)
        self.font = judge.engine.font_for(judge.FONT)
        self.environment = dict(
            run="1234",
            attempt="2",
            commit="e" * 40,
            driver=judge.assets.checksum(Path(judge.__file__)),
        )
        self.lock = "a" * 64
        self.source = Image.new("L", (143, 52), 135)
        self.source.paste(12, (14, 0, 130, 52))
        self.file = self.d / "context.png"
        self.source.save(self.file)
        self.inner = [14, 0, 130, 52]
        self.crop = self.source.crop(self.inner)
        self.pin = judge.assets.checksum(self.file)
        self.jobs = [(f"{i:032x}", self.file, self.inner, self.pin) for i in range(52)]
        self.rows = [
            judge.make_row(i, job, "" if i == 1 else "1,01", self.crop)
            for i, job in enumerate(self.jobs)
        ]
        self.raw = {
            "id": self.jobs[0][0],
            "image_sha256": self.pin,
            "inner": self.inner,
            "original_sha256": self.rows[0]["original_sha256"],
            "views": {
                "original": {
                    "cuts": None,
                    "size": list(self.crop.size),
                    "sha256": self.rows[0]["original_sha256"],
                    "greedy": {"text": " \t01, 2\n", "confidence": 0.95},
                },
                "wide": {"greedy": {"text": "unrelated"}},
            },
        }

    def test_native_pixels_and_exact_strip(self):
        judge.pin_adapter()
        row = judge.project_row(0, self.jobs[0], self.raw)
        self.assertEqual(row["text"], "01, 2")
        self.raw["views"]["wide"]["greedy"]["text"] = "any other string"
        self.raw["views"]["original"]["greedy"]["confidence"] = 0.01
        self.assertEqual(row, judge.project_row(0, self.jobs[0], self.raw))
        spy = Mock(return_value=0.0)
        self.assertEqual(judge.evaluate(self.jobs[0], row, self.font, spy), [0.0])
        pixels, text, rendered = spy.call_args.args
        self.assertEqual(text, "01, 2")
        with Image.open(io.BytesIO(pixels)) as image:
            self.assertEqual(image.size, (116, 52))
            self.assertEqual(image.tobytes(), self.crop.convert("RGB").tobytes())
        self.assertEqual(rendered, judge.engine.png(judge.engine.render(text, self.font)))
        raw = judge.project.query(self.crop, [text])
        self.assertEqual(row["query_sha256"], sha256(judge.ledger.encode(raw)).hexdigest())

    def test_empty_does_not_invoke_model(self):
        self.raw["views"]["original"]["greedy"]["text"] = " \t\n"
        row = judge.project_row(0, self.jobs[0], self.raw)
        spy = Mock()
        self.assertEqual(judge.evaluate(self.jobs[0], row, self.font, spy), [])
        spy.assert_not_called()
        self.assertFalse(judge.placeholders(["2·9", "3,5"], self.font))
        self.assertTrue(judge.placeholders(["5\U0010fffd"], self.font))

    def test_shifted_and_changed_claims_refused(self):
        for k, v in [
            ("image_sha256", "b" * 64),
            ("id", self.jobs[2][0]),
            ("inner", [15, 0, 129, 52]),
            ("original_sha256", "0" * 64),
        ]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                judge.project_row(0, self.jobs[0], dict(self.raw, **{k: v}))
        self.raw["views"]["original"]["cuts"] = [0, 1]
        with self.assertRaises(ValueError):
            judge.project_row(0, self.jobs[0], self.raw)
        with self.assertRaises(ValueError):
            judge.evaluate(self.jobs[0], dict(self.rows[0], text="17"), self.font, Mock())
        self.source.putpixel((22, 9), 0)
        self.source.save(self.file)
        with self.assertRaises(ValueError):
            judge.evaluate(self.jobs[0], self.rows[0], self.font, Mock())

    def test_invalid_score(self):
        for p in [-0.1, 1.1, True, float("nan"), None]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                judge.evaluate(self.jobs[0], self.rows[0], self.font, Mock(return_value=p))

    def test_slice_plans(self):
        for name, count in (("development", 1), ("line", 6)):
            plan = judge.schedule(name, 0, 0)
            self.assertEqual(len(plan), count)
            positions = [i for j in plan for i in range(j["start"], j["start"] + j["count"])]
            self.assertEqual(positions, list(range(judge.PANELS[name])))
        for first, size in ((1, 0), (0, -1), (0, 601), (3359, 2), (-1, 1)):
            with self.assertRaises(ValueError):
                judge.schedule("line", first, size)
        self.assertEqual(judge.schedule("line", 3313, 47), [{"start": 3313, "count": 47}])

    def emit(self, name, start, count, infer=None):
        path = self.d / name
        with path.open("x") as out, redirect_stdout(io.StringIO()):
            judge.score_blocks(
                out,
                self.jobs,
                self.rows,
                "development",
                self.lock,
                self.environment,
                judge.engine.REFERENCE,
                self.font,
                start,
                count,
                float("inf"),
                infer or Mock(return_value=0.625),
            )
        return path

    def test_ledger_and_empty(self):
        path = self.emit("blocks", 0, len(self.jobs))
        found, blocks = judge.collect([path], self.rows, "development", self.lock)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(len(found), len(self.jobs))
        self.assertEqual(found[1]["status"], "empty")
        self.assertIsNone(found[1]["prob_1"])
        self.assertEqual(found[2]["prob_1"], 0.625)
        self.assertEqual(found[20]["run"], self.environment["run"])
        again = self.emit("repeat", 4, 5)
        with self.assertRaisesRegex(ValueError, "Repeated field"):
            judge.collect([path, again], self.rows, "development", self.lock)
        with self.assertRaises(ValueError):
            judge.collect([path], self.rows, "line", self.lock)

    def test_interruption_and_ordered_recovery(self):
        with self.assertRaises(TimeoutError):
            self.emit("first", 0, 52, Mock(side_effect=[0.25, 0.87, TimeoutError()]))
        first = self.d / "first"
        found, _ = judge.collect([first], self.rows, "development", self.lock)
        self.assertEqual(sorted(found), [0, 1, 2])
        out = self.d / "final"
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            judge.recover_panel(self.rows, "development", self.lock, [first], out, False)
        self.assertFalse(out.exists())
        second = self.emit("second", 3, 49)
        with redirect_stdout(io.StringIO()):
            judge.recover_panel(self.rows, "development", self.lock, [second, first], out, False)
        rows = list(map(json.loads, (out / "results.jsonl").read_text().splitlines()))
        self.assertEqual([row["id"] for row in rows], [r["id"] for r in self.rows])
        meta = json.loads((out / "receipt.json").read_bytes())
        self.assertEqual(meta["scored"], 51)
        self.assertEqual(meta["results_sha256"], judge.assets.checksum(out / "results.jsonl"))

    def test_mocked_worker_checks_own_saved_slice(self):
        import score

        target = self.d / "slice"
        payload = {"answers": {"consistency": {"probabilities": {"0": 0.25, "1": 0.75}}}}
        with (
            patch.object(judge.platform, "system", return_value="Linux"),
            patch.object(judge.platform, "machine", return_value="x86_64"),
            patch.object(judge, "pillow", "13.0.0"),
            patch.object(
                score,
                "runtime",
                return_value={k: v for k, v in self.environment.items() if k != "driver"},
            ),
            patch.object(judge.engine, "server", return_value=nullcontext()),
            patch.object(judge.engine, "probes", return_value=judge.engine.REFERENCE),
            patch.object(judge.engine, "local", return_value=payload) as spy,
            redirect_stdout(io.StringIO()),
        ):
            judge.run("development", self.lock, self.jobs, self.rows, self.d, target, 0, 4, 60)
        self.assertEqual(spy.call_count, 3)
        receipt = json.loads((target / "runtime.json").read_bytes())
        self.assertEqual(receipt["notices_sha256"], judge.assets.checksum(target / "notices.txt"))
        self.assertEqual(receipt["run"], "1234")
        self.assertEqual(receipt["count"], 4)

    def test_shard_assignment_and_projection_integrity(self):
        # A tiny constructed roster exercises the two-shard interleave.
        panel = "line"
        projection = self.d / "input"
        for i in (0, 1):
            shard = self.d / f"line-pp-{i}"
            shard.mkdir()
            rows = [dict(self.raw, id=self.jobs[j][0]) for j in range(i, 4, 2)]
            pin = judge.publish(shard / "predictions.jsonl", rows)
            info = {
                "panel": panel,
                "engine": "pp",
                "count": 2,
                "part": i,
                "parts": 2,
                "settings": {"model_sha256": judge.MODEL, "preprocess": judge.RESIZE},
                "input_sha256": judge.predict.PANELS[panel][1],
                "ledger_sha256": pin,
            }
            judge.publish(shard / "runtime.json", [info])
        with (
            patch.dict(judge.PANELS, {panel: 4}),
            patch.object(judge.predict, "roster", return_value=self.jobs[:4]),
            redirect_stdout(io.StringIO()),
        ):
            pin = judge.project_panel(panel, self.d, projection)
            jobs, rows = judge.load(panel, projection, pin)
            self.assertEqual([r["id"] for r in rows], [job[0] for job in jobs])
            judge.preflight(jobs, rows)
            with self.assertRaises(ValueError):
                judge.load(panel, projection, "0" * 64)
            with self.assertRaises(FileExistsError):
                judge.project_panel(panel, self.d, projection)
            # Even a caller who supplies a new digest cannot inject an extra
            # field, replace an identifier or skip input verification.
            rows[3]["other"] = 0
            edited = self.d / "altered"
            edited.mkdir()
            book = json.loads((projection / "lock.json").read_bytes())
            book["claims_sha256"] = judge.publish(edited / "claims.jsonl", rows)
            changed = judge.publish(edited / "lock.json", [book])
            with self.assertRaisesRegex(ValueError, "Unexpected projected row"):
                judge.load(panel, edited, changed)
            with (shard / "predictions.jsonl").open("ab") as f:
                f.write(b" ")
            with self.assertRaises(ValueError):
                judge.project_panel(panel, self.d, self.d / "fresh")

    def test_bad_notices_rejected(self):
        path = self.emit("source", 0, 3)
        record = judge.ledger.decode(path.read_text().strip())
        bad = self.d / "bad"
        mutations = [
            {"query": "9" * 64},
            {"code": "0" * 64},
            {"probes": [0, 0, 0]},
            {"scores": [[], [], [0.2]]},
            {"scores": [[0.4], [0.6], [0.2]]},
            {"runtime": dict(record["runtime"], driver="bad")},
            {"runtime": dict(record["runtime"], commit=None)},
            {"runtime": dict(record["runtime"], placeholder=[1])},
        ]
        for mutation in mutations:
            bad.write_text(judge.ledger.token({**record, **mutation}))
            with self.assertRaises(ValueError):
                judge.collect([bad], self.rows, "development", self.lock)
        with self.assertRaises(ValueError):
            judge.collect([path], self.rows, "development", "5" * 64)


if __name__ == "__main__":
    unittest.main()
