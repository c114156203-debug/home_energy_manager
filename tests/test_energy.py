"""執行：python -m unittest discover tests   （於專案根目錄）"""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from energy import yearly_trend, peak_ratio, Appliance, FlatRate, TieredRate, TimeOfUseRate, calculate_bill, ApplianceFactory
from storage import validate_appliance, load_appliances, save_appliances


class TestEnergy(unittest.TestCase):
    def test_monthly_kwh(self):  # 冷氣 1000W x 8h x 30天 = 240 度
        self.assertAlmostEqual(Appliance("冷氣", 1000, 8).monthly_kwh(), 240)

    def test_flat(self):
        self.assertAlmostEqual(FlatRate(3.5).calculate(100), 350)

    def test_tiered_non_summer(self):  # 150度 = 120*1.78 + 30*2.26 = 281.4
        self.assertAlmostEqual(TieredRate(summer=False).calculate(150), 281.4)

    def test_tiered_summer(self):  # 150度 = 120*1.78 + 30*2.55 = 290.1
        self.assertAlmostEqual(TieredRate(summer=True).calculate(150), 290.1)

    def test_tiered_500(self):  # 120*1.78 + 210*2.26 + 170*3.13 = 1220.3
        self.assertAlmostEqual(TieredRate().calculate(500), 1220.3)

    def test_time_of_use(self):  # 100度, 尖峰占比0.4: 75 + 100*(0.4*4.93 + 0.6*1.99) = 75 + 316.6 = 391.6
        self.assertAlmostEqual(TimeOfUseRate(peak_share=0.4).calculate(100), 391.6)

    def test_time_of_use_summer_and_surcharge(self):  # 2100度, 占比0.5: 75 + 2100*(0.5*5.16+0.5*2.06) + 100*1.04
        self.assertAlmostEqual(TimeOfUseRate(summer=True, peak_share=0.5).calculate(2100), 75 + 2100 * 3.61 + 104)

    def test_peak_ratio_from_calendar(self):  # 2026/1：22個平日扣元旦=21天 -> 21*15/(31*24)
        self.assertAlmostEqual(peak_ratio(2026, 1), 21 * 15 / (31 * 24))
        self.assertAlmostEqual(peak_ratio(2026, 2), 15 * 15 / (28 * 24))  # 春節 5 個平日為離峰日

    def test_min_charge(self):  # 10度 = 17.8 元，未滿 100 元以 100 元計收
        self.assertAlmostEqual(TieredRate().calculate(10), 100)

    def test_bill(self):
        r = calculate_bill([Appliance("冷氣", 1000, 8)], FlatRate(3.5))
        self.assertAlmostEqual(r["cost"], 840)

    def test_factory(self):
        self.assertEqual(ApplianceFactory.create("冰箱").hours_per_day, 24)

    def test_validate(self):
        with self.assertRaises(ValueError):
            validate_appliance("電視", "abc", 4)
        with self.assertRaises(ValueError):
            validate_appliance("電視", 100, 30)

    def test_reject_nan_inf(self):
        for bad in ("nan", "inf"):
            with self.assertRaises(ValueError):
                validate_appliance("電視", bad, 4)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            save_appliances([Appliance("冷氣", 1000, 8)], path)
            self.assertEqual(load_appliances(path)[0].name, "冷氣")

    def test_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{bad")
            self.assertEqual(load_appliances(path), [])
            self.assertTrue(os.path.exists(path + ".bak"))


if __name__ == "__main__":
    unittest.main()
