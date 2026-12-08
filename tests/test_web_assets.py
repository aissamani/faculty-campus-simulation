"""Static verification tests for web/ 3D assets, ES module imports, and room alignment."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import unittest


class TestWebAssets(unittest.TestCase):
    """Verify web/ structure, JS syntax (if node present), imports, and trace alignment."""

    def test_required_web_files_exist(self) -> None:
        web_dir = pathlib.Path("web")
        for rel in (
            "index.html",
            "styles.css",
            "src/main.js",
            "src/scene.js",
            "src/campus.js",
            "src/agents.js",
            "src/pathfinding.js",
            "src/layout.js",
            "src/ui.js",
            "src/dashboard.js",
            "data/results.json",
            "data/traces/baseline.json",
            "data/traces/plus_20_students.json",
            "data/traces/one_lab_closed.json",
            "data/traces/cafeteria_plus_one_noon.json",
            "data/traces/shifted_timetable.json",
            "data/traces/smart_ventilation.json",
        ):
            p = web_dir / rel
            self.assertTrue(p.exists(), f"Missing web asset: {p}")
            self.assertGreater(p.stat().st_size, 0)

    def test_room_ids_aligned_between_sim_and_layout(self) -> None:
        layout_txt = pathlib.Path("web/src/layout.js").read_text(encoding="utf-8")
        trace = json.loads(
            pathlib.Path("web/data/traces/baseline.json").read_text(encoding="utf-8")
        )
        sim_rooms = set(trace["snapshots"][0]["rooms"].keys())
        layout_rooms = set(re.findall(r"^\s{2}([A-Z0-9_]+):\s*\{", layout_txt, re.M))
        self.assertEqual(sim_rooms, layout_rooms)
        self.assertEqual(len(sim_rooms), 23)

    def test_relative_es_module_imports_resolve(self) -> None:
        for jf in pathlib.Path("web/src").glob("*.js"):
            txt = jf.read_text(encoding="utf-8")
            for m in re.finditer(r"""from\s+['"](\.[^'"]+)['"]""", txt):
                target = (jf.parent / m.group(1)).resolve()
                self.assertTrue(target.exists(), f"Broken import {m.group(1)} in {jf}")

    def test_dom_ids_referenced_in_js_exist_in_html(self) -> None:
        html = pathlib.Path("web/index.html").read_text(encoding="utf-8")
        html_ids = set(re.findall(r'id="([^"]+)"', html))
        for jf in pathlib.Path("web/src").glob("*.js"):
            txt = jf.read_text(encoding="utf-8")
            for m in re.finditer(r'getElementById\(["\']([^"\']+)["\']\)', txt):
                dom_id = m.group(1)
                self.assertIn(dom_id, html_ids, f"Missing DOM id #{dom_id} referenced in {jf}")

    def test_js_syntax_if_node_available(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("node binary not installed in PATH")
        for jf in pathlib.Path("web/src").glob("*.js"):
            proc = subprocess.run(
                [node, "--check", str(jf)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Syntax error in {jf}:\n{proc.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
