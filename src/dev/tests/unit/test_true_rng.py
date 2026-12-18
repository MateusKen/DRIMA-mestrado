import random
import types
import unittest
from unittest import mock

from dev.tests.support import PROBE_BYTE, FakeSerialException, FakeTrueRNGDevice, attached_true_rng
from lib.io import true_rng
from lib.io.true_rng import TrueRNGError, TrueRNGSource


def listed(device, hwid):
    return types.SimpleNamespace(device=device, hwid=hwid)


def float_bytes(value):
    return (int(value * 2 ** 53) << 3).to_bytes(7, "big")


class PortDetectionTest(unittest.TestCase):
    def test_finds_every_known_device_ignoring_case(self):
        for vid_pid in true_rng.VID_PID_CONHECIDOS:
            with self.subTest(vid_pid=vid_pid):
                ports = [listed("COM3", "PCI\\VEN_8086"), listed("COM5", f"usb vid:pid={vid_pid.lower()} ser=1")]
                with attached_true_rng(FakeTrueRNGDevice(), listed_ports=ports):
                    self.assertEqual(TrueRNGSource._detectar_porta(), "COM5")

    def test_returns_none_when_no_port_matches(self):
        ports = [listed("COM1", None), listed("COM2", ""), listed("COM3", "USB VID:PID=1234:5678")]

        with attached_true_rng(FakeTrueRNGDevice(), listed_ports=ports):
            self.assertIsNone(TrueRNGSource._detectar_porta())

    def test_returns_none_without_pyserial(self):
        with attached_true_rng(FakeTrueRNGDevice()), mock.patch.object(true_rng, "_PYSERIAL_DISPONIVEL", False):
            self.assertIsNone(TrueRNGSource._detectar_porta())


class ConnectionTest(unittest.TestCase):
    def test_opens_the_detected_port_with_the_expected_settings(self):
        device = FakeTrueRNGDevice(data=PROBE_BYTE)

        with attached_true_rng(device) as sleeper:
            source = TrueRNGSource()

        port = device.ports[0]
        self.assertEqual(source._port_name, "COM7")
        self.assertEqual(
            (port.port, port.baudrate, port.timeout, port.dsrdtr, port.rtscts, port.dtr, port.rts, port.is_open),
            ("COM7", true_rng.BAUDRATE_PADRAO, true_rng.TIMEOUT_PADRAO_S, False, False, True, True, True),
        )
        self.assertEqual((true_rng.BAUDRATE_PADRAO, true_rng.TIMEOUT_PADRAO_S), (300, 5))
        self.assertEqual(device.buffer_resets, 1)
        self.assertEqual(device.bytes_served, 1)
        self.assertTrue(sleeper.called)

    def test_explicit_port_skips_detection(self):
        device = FakeTrueRNGDevice(data=PROBE_BYTE)

        with attached_true_rng(device, listed_ports=[]):
            source = TrueRNGSource(port="COM9")

        self.assertEqual(source._port_name, "COM9")
        self.assertEqual(device.ports[0].port, "COM9")

    def test_silent_device_gets_a_second_chance(self):
        device = FakeTrueRNGDevice(data=PROBE_BYTE, silent_reads=1)

        with attached_true_rng(device):
            TrueRNGSource()

        self.assertEqual(device.ports[0].dtr_history, [True, False, True])
        self.assertEqual(device.buffer_resets, 2)
        self.assertTrue(device.ports[0].is_open)

    def test_device_that_stays_silent_is_closed_and_reported(self):
        device = FakeTrueRNGDevice(silent_reads=2)

        with attached_true_rng(device), self.assertRaises(TrueRNGError) as caught:
            TrueRNGSource()

        self.assertFalse(device.ports[0].is_open)
        self.assertIn("COM7", str(caught.exception))

    def test_serial_errors_become_true_rng_errors(self):
        device = FakeTrueRNGDevice(open_error=FakeSerialException("access denied"))

        with attached_true_rng(device), self.assertRaises(TrueRNGError) as caught:
            TrueRNGSource()

        self.assertIn("COM7", str(caught.exception))
        self.assertIn("access denied", str(caught.exception))

    def test_missing_device_raises(self):
        with attached_true_rng(FakeTrueRNGDevice(), listed_ports=[]), self.assertRaises(TrueRNGError):
            TrueRNGSource()

    def test_missing_pyserial_raises(self):
        with attached_true_rng(FakeTrueRNGDevice()), \
                mock.patch.object(true_rng, "_PYSERIAL_DISPONIVEL", False), \
                self.assertRaises(TrueRNGError) as caught:
            TrueRNGSource(port="COM7")

        self.assertIn("pyserial", str(caught.exception))


class SourceTestCase(unittest.TestCase):
    def connect(self, data=b"", seed=None):
        self.device = FakeTrueRNGDevice(data=PROBE_BYTE + data, seed=seed)
        context = attached_true_rng(self.device)
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.source = TrueRNGSource()
        self.device.bytes_served = 0
        return self.source

    def feed(self, data):
        self.device.feed(data)


class RandomFloatTest(SourceTestCase):
    def test_uses_53_bits_from_seven_bytes(self):
        source = self.connect()
        cases = [
            (b"\x00" * 7, 0.0),
            (b"\x80" + b"\x00" * 6, 0.5),
            (b"\x40" + b"\x00" * 6, 0.25),
            (b"\xff" * 7, (2 ** 53 - 1) / 2 ** 53),
            (b"\x00" * 6 + b"\x07", 0.0),
            (b"\x00" * 6 + b"\x08", 2 ** -53),
        ]
        for data, expected in cases:
            with self.subTest(data=data.hex()):
                self.feed(data)
                served = self.device.bytes_served
                self.assertEqual(source.random(), expected)
                self.assertEqual(self.device.bytes_served - served, 7)

    def test_values_stay_in_the_unit_interval(self):
        source = self.connect(seed=1)

        values = [source.random() for _ in range(2000)]

        self.assertTrue(all(0.0 <= value < 1.0 for value in values))
        self.assertAlmostEqual(sum(values) / len(values), 0.5, delta=0.03)

    def test_uniform_scales_the_float(self):
        source = self.connect(float_bytes(0.5) + float_bytes(0.25) + float_bytes(0.0))

        self.assertEqual(source.uniform(2.0, 4.0), 3.0)
        self.assertEqual(source.uniform(-1.0, 1.0), -0.5)
        self.assertEqual(source.uniform(0.1, 0.9), 0.1)

    def test_short_read_raises(self):
        source = self.connect(b"\x01\x02\x03")

        with self.assertRaises(TrueRNGError):
            source.random()


class RandomIntegerTest(SourceTestCase):
    def test_maps_one_byte_into_the_interval(self):
        source = self.connect(bytes([0, 1, 2, 3, 4, 5]))

        self.assertEqual([source.randint(10, 12) for _ in range(6)], [10, 11, 12, 10, 11, 12])

    def test_rejects_bytes_that_would_bias_the_result(self):
        source = self.connect(bytes([255, 255, 4]))

        self.assertEqual(source.randint(0, 2), 1)
        self.assertEqual(self.device.bytes_served, 3)

    def test_wide_intervals_read_two_bytes(self):
        source = self.connect(b"\xff\xff" + (1002).to_bytes(2, "big"))

        self.assertEqual(source.randint(0, 1000), 1)
        self.assertEqual(self.device.bytes_served, 4)

    def test_swapped_bounds_are_accepted(self):
        source = self.connect(bytes([7]))

        self.assertEqual(source.randint(5, 2), 5)

    def test_single_value_interval(self):
        source = self.connect(bytes([200]))

        self.assertEqual(source.randint(3, 3), 3)

    def test_results_cover_the_whole_interval_evenly(self):
        source = self.connect(seed=2)

        counts = [0] * 6
        for _ in range(3000):
            counts[source.randint(0, 5)] += 1

        for count in counts:
            self.assertAlmostEqual(count / 3000, 1 / 6, delta=0.03)


class ChoiceTest(SourceTestCase):
    def test_choice_uses_randint_over_the_indices(self):
        source = self.connect(bytes([2, 0]))

        self.assertEqual(source.choice(["a", "b", "c"]), "c")
        self.assertEqual(source.choice(("D", "R")), "D")

    def test_choice_of_an_empty_sequence_raises_without_reading(self):
        source = self.connect()

        with self.assertRaises(IndexError):
            source.choice([])
        self.assertEqual(self.device.bytes_served, 0)

    def test_choices_walks_the_cumulative_weights(self):
        source = self.connect(float_bytes(0.1) + float_bytes(0.5) + float_bytes(0.9))

        self.assertEqual(source.choices(["a", "b", "c"], weights=[1, 2, 1], k=3), ["a", "b", "c"])

    def test_choices_without_weights_is_uniform(self):
        source = self.connect(float_bytes(0.0) + float_bytes(0.4) + float_bytes(0.99))

        self.assertEqual(source.choices("xyz", k=3), ["x", "y", "z"])
        self.assertEqual(self.device.bytes_served, 21)

    def test_choices_never_picks_a_zero_weight_inside_the_list(self):
        source = self.connect(seed=3)

        picks = source.choices(["a", "b", "c", "d"], weights=[0.2, 0.0, 0.8, 0.0], k=2000)

        self.assertEqual(set(picks), {"a", "c"})
        self.assertAlmostEqual(picks.count("a") / 2000, 0.2, delta=0.03)

    @unittest.expectedFailure
    def test_choices_never_picks_a_leading_zero_weight(self):
        source = self.connect(b"\x00" * 7)

        self.assertEqual(source.choices(["E", "NE", "N"], weights=[0.0, 0.5, 0.5]), ["NE"])

    def test_sample_returns_distinct_items(self):
        source = self.connect(seed=4)
        population = list(range(10))

        picked = source.sample(population, 4)
        everything = source.sample(population, 10)

        self.assertEqual(len(set(picked)), 4)
        self.assertTrue(set(picked) <= set(population))
        self.assertEqual(sorted(everything), population)
        self.assertEqual(population, list(range(10)))
        self.assertEqual(source.sample(population, 0), [])

    def test_sample_follows_the_drawn_indices(self):
        source = self.connect(bytes([2, 0, 1]))

        self.assertEqual(source.sample(["a", "b", "c", "d"], 3), ["c", "a", "d"])

    def test_sample_larger_than_the_population_raises(self):
        source = self.connect()

        with self.assertRaises(ValueError):
            source.sample([1, 2, 3], 4)


class SourceLifecycleTest(SourceTestCase):
    def test_close_closes_the_port_and_can_be_repeated(self):
        source = self.connect()

        source.close()
        source.close()

        self.assertFalse(self.device.ports[0].is_open)

    def test_reading_after_close_reconnects(self):
        source = self.connect(seed=5)
        source.close()

        value = source.random()

        self.assertTrue(0.0 <= value < 1.0)
        self.assertEqual(len(self.device.ports), 2)
        self.assertTrue(self.device.ports[1].is_open)


class ModuleSwitchTest(unittest.TestCase):
    def test_disabled_by_default_and_falls_back_to_the_random_module(self):
        with attached_true_rng(FakeTrueRNGDevice()):
            self.assertFalse(true_rng.is_enabled())
            self.assertIs(true_rng.get_generator(), random)

    def test_enabling_connects_once_and_serves_the_device(self):
        device = FakeTrueRNGDevice(data=PROBE_BYTE)

        with attached_true_rng(device):
            ok, message = true_rng.set_enabled(True)
            generator = true_rng.get_generator()
            again = true_rng.set_enabled(True)

            self.assertTrue(ok)
            self.assertIn("COM7", message)
            self.assertTrue(true_rng.is_enabled())
            self.assertIsInstance(generator, TrueRNGSource)
            self.assertTrue(again[0])
            self.assertIs(true_rng.get_generator(), generator)
            self.assertEqual(len(device.ports), 1)

    def test_disabling_closes_the_device_and_returns_to_the_random_module(self):
        device = FakeTrueRNGDevice(data=PROBE_BYTE)

        with attached_true_rng(device):
            true_rng.set_enabled(True)
            ok, message = true_rng.set_enabled(False)

            self.assertTrue(ok)
            self.assertTrue(message)
            self.assertFalse(true_rng.is_enabled())
            self.assertIs(true_rng.get_generator(), random)
            self.assertFalse(device.ports[0].is_open)
            self.assertEqual(true_rng.set_enabled(False)[0], True)

    def test_failed_enable_reports_the_error_and_stays_disabled(self):
        with attached_true_rng(FakeTrueRNGDevice(), listed_ports=[]):
            ok, message = true_rng.set_enabled(True)

            self.assertFalse(ok)
            self.assertIn("TrueRNG", message)
            self.assertFalse(true_rng.is_enabled())
            self.assertIs(true_rng.get_generator(), random)

    def test_module_state_is_restored_after_each_test(self):
        self.assertIsNone(true_rng._instancia)
        self.assertFalse(true_rng._habilitado)


if __name__ == "__main__":
    unittest.main()
