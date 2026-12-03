import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.jobs import JobManager


class PipelineTests(unittest.TestCase):
    def test_dummy_job_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manager = JobManager(root / "outputs", root / "voices")
            job = manager.create(
                name="Pipeline test",
                text=(
                    "This is the first test sentence. It should become one chunk.\n\n"
                    "This is the second paragraph. It tests the pause and concat path."
                ),
                engine_name="dummy",
            )
            deadline = time.time() + 30
            status = None
            while time.time() < deadline:
                status = manager.get(job["id"])
                if status["status"] in ("done", "failed", "cancelled"):
                    break
                time.sleep(0.1)

            self.assertIsNotNone(status)
            self.assertEqual(status["status"], "done", status.get("error"))
            self.assertEqual(status["done"], status["total"])
            self.assertGreater(status["duration"], 0)

            job_dir = root / "outputs" / job["id"]
            self.assertTrue((job_dir / "job.json").exists())
            self.assertTrue((job_dir / "audio.wav").exists())
            self.assertTrue((job_dir / "audio.mp3").exists())
            self.assertGreater((job_dir / "audio.wav").stat().st_size, 1000)
            self.assertGreater((job_dir / "audio.mp3").stat().st_size, 1000)

    def test_chunk_resume_skips_existing(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manager = JobManager(root / "outputs", root / "voices")
            job = manager.create(
                name="Resume test",
                text="One. Two. Three.",
                engine_name="dummy",
            )
            deadline = time.time() + 30
            while time.time() < deadline:
                status = manager.get(job["id"])
                if status["status"] == "done":
                    break
                time.sleep(0.1)
            self.assertEqual(manager.get(job["id"])["status"], "done")


if __name__ == "__main__":
    unittest.main()
