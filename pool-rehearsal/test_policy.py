import unittest

from compare import DAY, contiguous
from policy import BOOT, A, B, expected, read_range, verdict


def entry(uid=1000, w=1, t=10):
    return {
        "user_id": uid,
        "difficulty": w,
        "n_time": t,
        "job_id": "ab",
        "extranonce2": "00",
        "nonce": "00",
    }


class Tests(unittest.TestCase):
    def test_time_policy(self):
        now = 10 * DAY
        one, two, three = [entry(t=now - i * DAY - 300) for i in range(3)]
        self.assertEqual(contiguous([three, one], now), [one])
        self.assertEqual(contiguous([three, two, one], now), [one, two, three])
        self.assertEqual(contiguous([two], now), [])
        for lag in (DAY, DAY - 2, DAY + 2, -5, 8 * DAY):
            with self.assertRaises(ValueError):
                contiguous([entry(t=now - lag)], now)

    def test_share(self):
        self.assertEqual(expected([entry(), entry(1001, 3)], 400), {A: 100, B: 300})
        self.assertEqual(expected([], 400), {BOOT: 400})

    def test_bad_inputs(self):
        for group in [
            [entry(), entry()],
            [entry(w=0)],
            [entry(w=256)],
            [entry(), entry(1001, 2)],
        ]:
            with self.assertRaises(ValueError):
                expected(group, 400)

    def test_boundaries(self):
        rows = [entry(t=i) for i in range(201)]

        def fetch(lo, hi):
            return [r for r in rows if lo <= r["n_time"] <= hi][:100]

        self.assertEqual(read_range(fetch, 0, 200), rows)
        self.assertIsNone(read_range(lambda a, b: [entry()] * 100, 10, 10))
        with self.assertRaises(ValueError):
            read_range(lambda a, b: [entry()], 1, 9)

    def test_faults(self):
        r = {
            "health": "OK",
            "exit": 0,
            "bits": "1c00ffff",
            "mode": True,
            "raw": "fixture",
            "shares": [entry()],
            "seed": [[1000, 10, 1, "00"]],
            "wire": [[A, 400]],
            "reward": 400,
            "metrics": [
                f'coinbase_output{{index="0",address="{A}"}} 400',
                "coinbase_total 400",
            ],
        }
        self.assertEqual(verdict(r), "MATCH")
        for diff, status in [
            ({"raw": ""}, "UNKNOWN"),
            ({"health": ""}, "UNKNOWN"),
            ({"shares": []}, "INCOMPLETE"),
            ({"reward": 401}, "AMOUNT_MISMATCH"),
            ({"wire": [[B, 400]]}, "METRICS_DISAGREE"),
            ({"metrics": []}, "UNKNOWN"),
            ({"mode": False}, "UNKNOWN"),
            (
                {
                    "wire": [[B, 400]],
                    "metrics": [
                        f'coinbase_output{{index="0",address="{B}"}} 400',
                        "coinbase_total 400",
                    ],
                },
                "SPLIT_MISMATCH",
            ),
        ]:
            self.assertEqual(verdict({**r, **diff}), status)


if __name__ == "__main__":
    unittest.main()
