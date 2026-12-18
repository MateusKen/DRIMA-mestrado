import contextlib
import io
import random
import types
import unittest
from unittest import mock

from lib.io import true_rng
from lib.models import Agent, World
from lib.simulation import AgentSpawner, WorldUpdater

TOLERANCE = 1e-9
DELTA_P_DET = 0.3
DELTA_P_RAND = 0.1
DIRECTION_NAMES = ("E", "NE", "N", "NW", "W", "SW", "S", "SE", "X")
DIRECTION_VECTORS = ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (0, 0))
PROBE_BYTE = b"\x5a"


def one_hot(index):
    pattern = [0.0] * 9
    pattern[index] = 1.0
    return pattern


def direction_pattern(name):
    return one_hot(DIRECTION_NAMES.index(name))


def uniform_pattern():
    return [1 / 9] * 9


def random_pattern(generator):
    weights = [generator.random() for _ in range(9)]
    total = sum(weights)
    return [weight / total for weight in weights]


def additive_update(pattern, neighbor_pattern, delta_p):
    raised = [value + delta_p if value < other else value for value, other in zip(pattern, neighbor_pattern)]
    total = sum(raised)
    return [value / total for value in raised]


def make_agent(name, kind, position, pattern=None, delta_p=0.1):
    chosen = list(pattern) if pattern is not None else uniform_pattern()
    return Agent(name, kind, chosen, position, delta_p)


def make_world(width=10, height=10, agents=(), delta_p_mode="Global", delta_p_det=DELTA_P_DET, delta_p_rand=DELTA_P_RAND):
    world = World(width, height, delta_p_det, delta_p_rand, delta_p_mode=delta_p_mode)
    for agent in agents:
        world.adicionar_agente(agent)
    return world


def mixed_world(seed, width=8, height=6, count=14, delta_p_mode="Global"):
    generator = random.Random(seed)
    agents = []
    for index in range(count):
        kind = "D" if index % 3 == 0 else "R"
        if kind == "D":
            pattern = one_hot(generator.randrange(9))
        else:
            pattern = random_pattern(generator)
        position = (generator.randrange(width), generator.randrange(height))
        agents.append(make_agent(f"{kind}{index:02d}", kind, position, pattern, generator.uniform(0.01, 0.3)))
    return make_world(width, height, agents, delta_p_mode=delta_p_mode)


def snapshot(agents):
    return [
        (agent.nome, agent.tipo, tuple(agent.posicao), list(agent.padrao_movimento), agent.delta_p)
        for agent in agents
    ]


def signed_step(delta, size):
    value = delta % size
    return value - size if value > size // 2 else value


def step_between(before, after, width, height):
    return signed_step(after[0] - before[0], width), signed_step(after[1] - before[1], height)


def toroidal_distance(first, second, width, height):
    dx = abs(first[0] - second[0])
    dy = abs(first[1] - second[1])
    return max(min(dx, width - dx), min(dy, height - dy))


@contextlib.contextmanager
def quiet():
    with contextlib.redirect_stdout(io.StringIO()) as buffer:
        yield buffer


class PatternAssertions:
    def assertValidPattern(self, pattern, tolerance=TOLERANCE):
        self.assertEqual(len(pattern), 9)
        self.assertTrue(all(value >= 0 for value in pattern), pattern)
        self.assertAlmostEqual(sum(pattern), 1.0, delta=tolerance)

    def assertPatternAlmostEqual(self, actual, expected, tolerance=TOLERANCE):
        self.assertEqual(len(actual), len(expected))
        for actual_value, expected_value in zip(actual, expected):
            self.assertAlmostEqual(actual_value, expected_value, delta=tolerance)


class SimulationTestCase(PatternAssertions, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(random.setstate, random.getstate())
        for name, value in (("_instancia", None), ("_habilitado", False)):
            patcher = mock.patch.object(true_rng, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class FakeSerialException(Exception):
    pass


class FakeSerialPort:
    def __init__(self, device):
        self.device = device
        self.port = None
        self.baudrate = None
        self.timeout = None
        self.dsrdtr = None
        self.rtscts = None
        self.rts = None
        self.is_open = False
        self.dtr_history = []

    @property
    def dtr(self):
        return self.dtr_history[-1] if self.dtr_history else None

    @dtr.setter
    def dtr(self, value):
        self.dtr_history.append(value)

    def open(self):
        if self.device.open_error is not None:
            raise self.device.open_error
        self.is_open = True

    def close(self):
        self.is_open = False

    def reset_input_buffer(self):
        self.device.buffer_resets += 1

    def read(self, size):
        return self.device.read(size)


class FakeTrueRNGDevice:
    def __init__(self, data=b"", seed=None, silent_reads=0, open_error=None,
                 port_name="COM7", hwid="USB VID:PID=04D8:F5FE SER=TEST"):
        self.pending = bytearray(data)
        self.source = random.Random(seed) if seed is not None else None
        self.silent_reads = silent_reads
        self.open_error = open_error
        self.port_name = port_name
        self.hwid = hwid
        self.ports = []
        self.bytes_served = 0
        self.buffer_resets = 0

    def feed(self, data):
        self.pending.extend(data)

    def read(self, size):
        if self.silent_reads:
            self.silent_reads -= 1
            return b""
        chunk = bytes(self.pending[:size])
        del self.pending[:size]
        if len(chunk) < size and self.source is not None:
            chunk += self.source.randbytes(size - len(chunk))
        self.bytes_served += len(chunk)
        return chunk

    def serial_module(self):
        return types.SimpleNamespace(Serial=self._create_port, SerialException=FakeSerialException)

    def listed_port(self):
        return types.SimpleNamespace(device=self.port_name, hwid=self.hwid)

    def _create_port(self):
        port = FakeSerialPort(self)
        self.ports.append(port)
        return port


@contextlib.contextmanager
def attached_true_rng(device, listed_ports=None):
    ports = [device.listed_port()] if listed_ports is None else list(listed_ports)
    sleeper = mock.Mock()
    with mock.patch.object(true_rng, "_PYSERIAL_DISPONIVEL", True), \
            mock.patch.object(true_rng, "serial", device.serial_module(), create=True), \
            mock.patch.object(true_rng, "list_ports", types.SimpleNamespace(comports=lambda: list(ports)), create=True), \
            mock.patch.object(true_rng, "time", types.SimpleNamespace(sleep=sleeper)), \
            mock.patch.object(true_rng, "_instancia", None), \
            mock.patch.object(true_rng, "_habilitado", False):
        yield sleeper


def spawned_world(seed, width=8, height=6, count=15, delta_p_mode="Global", delta_p_det=DELTA_P_DET, delta_p_rand=DELTA_P_RAND):
    world = World(width, height, delta_p_det, delta_p_rand, delta_p_mode=delta_p_mode)
    state = random.getstate()
    random.seed(seed)
    spawner = AgentSpawner(world)
    for _ in range(count):
        spawner.spawn_randomly()
    random.setstate(state)
    world.estados = [[agent.clone() for agent in world.agentes]]
    return world


def run_step(world, synchronous=True, sub_iterations=1, use_true_rng=False):
    if synchronous and use_true_rng:
        WorldUpdater.update_synchronously_true_rng(world)
    elif synchronous:
        WorldUpdater.update_synchronously(world)
    elif use_true_rng:
        WorldUpdater.update_asynchronously_true_rng(world, sub_iterations)
    else:
        WorldUpdater.update_asynchronously(world, sub_iterations)


def build_history(world, steps, synchronous=True, sub_iterations=1, use_true_rng=False, start=0):
    runner = World(world.largura, world.altura, world.delta_p_det, world.delta_p_rand, delta_p_mode=world.delta_p_mode)
    runner.agentes = [agent.clone() for agent in world.estados[start]]
    for _ in range(steps):
        run_step(runner, synchronous, sub_iterations, use_true_rng)
        world.estados.append([agent.clone() for agent in runner.agentes])
    return world.estados


def world_config(world, **overrides):
    config = {
        "largura_da_grade": world.largura, "altura_da_grade": world.altura,
        "delta_p_deterministico": world.delta_p_det, "delta_p_aleatorio": world.delta_p_rand,
        "numero_de_iteracoes": max(len(world.estados) - 1, 0), "modo_da_interacao": 0,
        "delta_p_mode": world.delta_p_mode, "async_sub_iterations": 1, "usar_truerng": False,
    }
    config.update(overrides)
    return config


def rebuild_world(data):
    config = data["config"]
    world = World(
        config["largura_da_grade"], config["altura_da_grade"],
        config["delta_p_deterministico"], config["delta_p_aleatorio"],
        delta_p_mode=config.get("delta_p_mode", "Global"),
    )
    world.estados = [
        [
            Agent(item["nome"], item["tipo"], item["padrao_movimento"], tuple(item["posicao"]), item.get("delta_p", 0.1))
            for item in frame
        ]
        for frame in data["states"]
    ]
    world.agentes = [agent.clone() for agent in world.estados[0]] if world.estados else []
    return world
