"""uv run python -m unittest"""
import io
import json
import struct
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import import_parts
import read_package
from tests import FIXTURES

SAMPLES = Path(__file__).parents[2] / "docs" / "brief" / "Sample Parts"


def load(*paths):
    """Files from disk as the customer would give them: (name, bytes)."""
    return [(path.name, path.read_bytes()) for path in paths]


def glb(doc):
    """A GLB file holding only this glTF document."""
    body = json.dumps(doc).encode()
    return b"glTF" + (2).to_bytes(4, "little") + (20 + len(body)).to_bytes(4, "little") + len(body).to_bytes(4, "little") + b"JSON" + body


class WhatTheFilesSay(unittest.TestCase):
    def test_a_package_zip_gives_the_made_part_and_leaves_mass_for_the_customer(self):
        out = import_parts.read_files(load(FIXTURES / "cable-guide-fixture.zip"))
        [plate] = out["parts"]
        self.assertEqual((plate["partNumber"], plate["size"], plate["mass"]), ("CG-101", {"length": 100, "width": 50, "height": 4}, None))
        self.assertEqual(plate["from"], {"partNumber": "parts list", "size": "drawing"})
        self.assertEqual(plate["material"], "6061-T6 aluminum")  # under GENERAL REQUIREMENTS on the drawing
        self.assertEqual(plate["notes"], [])
        self.assertEqual([s["name"].split()[0] for s in out["skipped"]], ["CG-100", "CG-901"])  # on the list, no model: not packed

    def test_models_with_their_parts_file_give_size_mass_and_the_shafts_round_body(self):
        out = import_parts.read_files(load(*sorted(SAMPLES.glob("*.glb")), SAMPLES / "parts.json"))  # the folder's README is the brief's, not a part file
        self.assertEqual(out["skipped"], [])
        got = {p["partNumber"]: (list(p["size"].values()), p["mass"], p["bodyDiameter"], p["notes"]) for p in out["parts"]}
        self.assertEqual(got, {"PART-001": ([360.0, 220.0, 258.0], 21.5, None, []),      # the parts file and the meshes agree: no notes
                               "PART-002": ([1530.0, 172.0, 172.0], 27.0, 88.0, []),
                               "PART-003": ([435.0, 445.0, 254.0], 11.8, None, [])})
        self.assertEqual({p["partNumber"]: p["material"] for p in out["parts"]}, {"PART-001": "4140 steel", "PART-002": "4140 steel", "PART-003": "6061-T6 aluminum"})

    def test_a_model_on_its_own_gives_a_size_to_check_and_no_mass(self):
        [bracket] = import_parts.read_files(load(SAMPLES / "PART-001-machined-steel-bracket.glb"))["parts"]
        self.assertEqual((bracket["partNumber"], bracket["description"], bracket["mass"]), ("PART-001", "Machined steel bracket", None))
        self.assertEqual(bracket["size"], {"length": 360.0, "width": 258.0, "height": 220.0})  # glTF's y is up until a parts file says otherwise
        self.assertIn("which side is down", bracket["notes"][0])

    def test_a_node_that_moves_and_scales_its_mesh_moves_and_scales_the_size(self):
        doc = {"scenes": [{"nodes": [0, 1]}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
               "accessors": [{"min": [0, 0, 0], "max": [1, 2, 3]}],
               "nodes": [{"mesh": 0}, {"mesh": 0, "translation": [10, 0, 0], "scale": [2, 1, 1]}]}
        self.assertEqual(import_parts.read_glb(glb(doc))["extents"], [12.0, 2.0, 3.0])  # x runs from 0 to 10 + 2 × 1

    def test_a_model_whose_nodes_loop_or_fan_out_is_refused_not_walked(self):
        chain = [{"children": [i + 1, i + 1]} for i in range(60)] + [{}]  # each node listed twice by the one above: 2^60 walks if followed
        for nodes in ([{"children": [0]}], chain):
            with self.subTest(nodes=len(nodes)), self.assertRaisesRegex(ValueError, "used twice"):
                import_parts.read_glb(glb({"scenes": [{"nodes": [0]}], "nodes": nodes, "meshes": []}))

    def test_what_cannot_be_read_is_named_not_dropped(self):
        pkg = {Path(k).name: v for k, v in read_package.load_zip(FIXTURES / "cable-guide-fixture.zip").items()}
        drawing, bom = next(n for n in pkg if n.endswith(".pdf")), next(n for n in pkg if n.endswith(".csv"))
        step = next(v for n, v in pkg.items() if n.endswith(".step")).replace(b"VERTEX_POINT('',#", b"VERTEX_POINT('',#9999", 1)
        huge = {"scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                "accessors": [{"min": [0, 0, 0], "max": [10**400, 1, 1]}]}  # a whole number too big for a float
        odd = [("model-list.json", json.dumps({"parts": [{"id": "A", "model": ["x.glb"]}]}).encode()),
               ("name-number.json", json.dumps({"parts": [{"id": "A", "name": 5, "dimensions_mm": [1, 2, 3]}]}).encode()),
               ("deep.json", b"[" * 10**5 + b"]" * 10**5),
               ("node-list.glb", glb({"scenes": [{"nodes": [0]}], "nodes": [[1]]})), ("huge.glb", glb(huge)),
               ("dangling.step", step), (drawing, pkg[drawing]), (bom, pkg[bom])]  # a package whose model points at nothing
        out = import_parts.read_files([("notes.txt", b"hello"), ("broken.glb", b"glTF"), ("other.json", b'{"a": 1}'),
                                       *load(FIXTURES / "cable-guide-submission.json"), *odd])
        self.assertEqual(out["parts"], [])
        self.assertEqual({s["name"] for s in out["skipped"]},
                         {"notes.txt", "broken.glb", "other.json", "cable-guide-submission.json", *(name for name, _ in odd)})

    def test_a_zip_that_unpacks_too_large_is_refused_before_it_is_read(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.step", b"0" * 3000)
        with mock.patch.object(read_package, "MAX_PACKAGE", 2000), self.assertRaisesRegex(ValueError, "unpacks to more than"):
            import_parts.read_files([("big.zip", packed.getvalue())])
        with self.assertRaisesRegex(ValueError, "not a zip"):
            import_parts.read_files([("fake.zip", b"not a zip")])

    def test_spoofed_zip_headers_and_cumulative_multi_zip_size_are_refused(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.step", b"0" * 3000)
        # lie about uncompressed size in both headers (3000 -> 10): refused as ValueError, never unpacks 3000 bytes
        spoofed = packed.getvalue().replace(struct.pack("<I", 3000), struct.pack("<I", 10))
        with mock.patch.object(read_package, "MAX_PACKAGE", 2000), self.assertRaises(ValueError):
            import_parts.read_files([("spoofed.zip", spoofed)])

        # if a zip stream yields more bytes than its ZipInfo.file_size claims, the streaming cap still stops it
        tiny = io.BytesIO()
        with zipfile.ZipFile(tiny, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.txt", b"0" * 10)
        with mock.patch.object(read_package, "MAX_PACKAGE", 2000), \
             mock.patch.object(zipfile.ZipFile, "open", return_value=io.BytesIO(b"0" * 3000)), \
             self.assertRaisesRegex(ValueError, "unpacks to more than"):
            read_package.load_zip(io.BytesIO(tiny.getvalue()))

        small = io.BytesIO()
        with zipfile.ZipFile(small, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.txt", b"0" * 1200)
        # each zip is under the cap on its own, but together they exceed it
        with mock.patch.object(read_package, "MAX_PACKAGE", 2000), self.assertRaisesRegex(ValueError, "unpacks to more than"):
            import_parts.read_files([("one.zip", small.getvalue()), ("two.zip", small.getvalue())])

    def test_corrupt_pdf_in_package_falls_back_to_model_instead_of_crashing(self):
        pkg = read_package.load_zip(FIXTURES / "cable-guide-fixture.zip")
        step = next((Path(k).name, v) for k, v in pkg.items() if k.endswith(".step"))
        bom = next((Path(k).name, v) for k, v in pkg.items() if k.endswith(".csv"))
        out = import_parts.read_files([("broken.pdf", b"%PDF-1.4\nnot-really-a-pdf"), step, bom])
        self.assertEqual([p["partNumber"] for p in out["parts"]], ["CG-101"])
        self.assertTrue(any("couldn't read this PDF" in note for note in out["parts"][0]["notes"]))
        self.assertEqual({s["name"] for s in out["skipped"]}, {"broken.pdf", bom[0]})

    def test_parts_json_rejects_booleans_and_non_finite_numbers(self):
        bool_json = json.dumps({"parts": [{"id": "P-1", "mass_kg": True, "dimensions_mm": [True, 10, 20]}]}).encode()
        out = import_parts.read_files([("parts.json", bool_json)])
        self.assertEqual((out["parts"][0]["mass"], out["parts"][0]["size"]), (None, None))

        huge = json.dumps({"parts": [{"id": "P-1", "mass_kg": 10**400, "dimensions_mm": [10**400, 10, 20]}]}).encode()
        out = import_parts.read_files([("parts.json", huge)])  # too big for a float: no value, not a crash
        self.assertEqual((out["parts"][0]["mass"], out["parts"][0]["size"]), (None, None))

        for bad in (b'{"parts": [{"id": "P-1", "mass_kg": Infinity}]}', b'{"parts": [{"id": "P-1", "mass_kg": NaN}]}'):
            with self.subTest(bad=bad):
                out = import_parts.read_files([("parts.json", bad)])
                self.assertEqual(out["parts"], [])
                self.assertEqual([s["name"] for s in out["skipped"]], ["parts.json"])


if __name__ == "__main__":
    unittest.main()
