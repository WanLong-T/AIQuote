import base64
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

scripts = Path(__file__).resolve().parents[4] / "platform" / "scripts"
engine = runpy.run_path(str(scripts / "cost-engine.py"))


class JiangsuCostTest(unittest.TestCase):
    def setUp(self):
        self.payload = dict(province="江苏省", profession="建筑工程", taxMode="一般计税")

    def test_fixed_prices(self):
        rows = engine["cost_quotas"](self.payload, None)
        self.assertEqual(len(rows), 3114)
        self.assertFalse({"13-167", "20-1"} & {r["code"] for r in rows})
        for row in rows:
            p = row["general"]
            self.assertAlmostEqual(p["unitPrice"], p["labour"] + p["material"] + p["machine"])

    def test_tax_and_catalog_guard(self):
        for args in [dict(taxMode="简易计税"), dict(provincialQuotas=[dict(code="5-1")])]:
            with self.assertRaises(ValueError):
                engine["cost_quotas"]({**self.payload, **args}, None)

    @patch.dict("os.environ", {"COST_AI_MATCH_LIMIT": "0"})
    def test_calculate(self):
        for code in ("5-1", "13-167", "20-1"):
            raw = f"项目编码,项目名称,计量单位,工程量\n{code},基础垫层,m³,100\n"
            self.payload.update(fileName="test.csv", fileBase64=base64.b64encode(raw.encode("utf-8-sig")).decode())
            if code != "5-1":
                with self.assertRaisesRegex(ValueError, "单独复核"):
                    engine["calculate"](self.payload)
                continue
            result = engine["calculate"](self.payload)
            self.assertEqual(result["source"], "江苏省建筑工程定额")
            self.assertAlmostEqual(result["items"][0]["subtotal"], 43076)
