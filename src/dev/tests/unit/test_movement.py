import random
import unittest
from unittest import mock

from dev.tests.support import (
    DIRECTION_NAMES, DIRECTION_VECTORS, SimulationTestCase, direction_pattern, make_agent, make_world,
    one_hot, snapshot, step_between, uniform_pattern,
)
from lib.io import true_rng
from lib.simulation import MovementHandler
import lib.simulation.movement as movement_module


class RecordingChoices:
    def __init__(self, picked_index):
        self.picked_index = picked_index
        self.calls = []

    def choices(self, population, weights=None, k=1):
        self.calls.append((list(population), list(weights), k))
        return [population[self.picked_index]]


class DeterministicMovementTest(SimulationTestCase):
    def test_moves_one_cell_in_the_direction_of_the_maximum_weight(self):
        for index, name in enumerate(DIRECTION_NAMES):
            with self.subTest(direction=name):
                agent = make_agent("D01", "D", (5, 5), one_hot(index))
                world = make_world(10, 10, [agent])

                MovementHandler.move_agent(agent, world)

                expected = (5 + DIRECTION_VECTORS[index][0], 5 + DIRECTION_VECTORS[index][1])
                self.assertEqual(agent.posicao, expected)

    def test_north_decreases_y_because_the_y_axis_is_inverted(self):
        agent = make_agent("D01", "D", (3, 3), direction_pattern("N"))

        MovementHandler.move_agent(agent, make_world(10, 10, [agent]))

        self.assertEqual(agent.posicao, (3, 2))

    def test_ties_go_to_the_first_direction_of_the_list(self):
        cases = [
            (uniform_pattern(), (1, 0)),
            ([0, 0, 0.5, 0, 0, 0, 0.5, 0, 0], (0, -1)),
            ([0, 0, 0, 0, 0, 0, 0, 0.5, 0.5], (1, 1)),
        ]
        for pattern, step in cases:
            with self.subTest(pattern=pattern):
                agent = make_agent("D01", "D", (5, 5), pattern)
                MovementHandler.move_agent(agent, make_world(10, 10, [agent]))
                self.assertEqual(agent.posicao, (5 + step[0], 5 + step[1]))

    def test_deterministic_agents_do_not_use_any_random_generator(self):
        agent = make_agent("D01", "D", (1, 1), direction_pattern("SW"))
        world = make_world(4, 4, [agent])
        generator = mock.Mock()

        with mock.patch.object(movement_module, "random", generator), \
                mock.patch.object(true_rng, "get_generator", return_value=generator):
            MovementHandler.move_agent(agent, world)
            MovementHandler.move_agent_true_rng(agent, world)

        self.assertEqual(generator.mock_calls, [])
        self.assertEqual(agent.posicao, (3, 3))

    def test_the_pattern_is_not_changed_by_moving(self):
        agent = make_agent("D01", "D", (0, 0), direction_pattern("NE"))

        MovementHandler.move_agent(agent, make_world(5, 5, [agent]))

        self.assertEqual(agent.padrao_movimento, direction_pattern("NE"))


class ToroidalMovementTest(SimulationTestCase):
    def test_every_edge_wraps_around(self):
        width, height = 7, 4
        cases = [
            ("E", (width - 1, 2), (0, 2)),
            ("W", (0, 2), (width - 1, 2)),
            ("N", (3, 0), (3, height - 1)),
            ("S", (3, height - 1), (3, 0)),
            ("NW", (0, 0), (width - 1, height - 1)),
            ("NE", (width - 1, 0), (0, height - 1)),
            ("SW", (0, height - 1), (width - 1, 0)),
            ("SE", (width - 1, height - 1), (0, 0)),
        ]
        for name, start, end in cases:
            with self.subTest(direction=name):
                agent = make_agent("D01", "D", start, direction_pattern(name))
                MovementHandler.move_agent(agent, make_world(width, height, [agent]))
                self.assertEqual(agent.posicao, end)

    def test_one_cell_wide_world_keeps_the_agent_inside(self):
        for name in DIRECTION_NAMES:
            with self.subTest(direction=name):
                agent = make_agent("D01", "D", (0, 2), direction_pattern(name))
                MovementHandler.move_agent(agent, make_world(1, 5, [agent]))
                self.assertEqual(agent.posicao[0], 0)
                self.assertTrue(0 <= agent.posicao[1] < 5)

    def test_returns_to_the_start_after_a_full_lap(self):
        width, height = 7, 5
        for name, laps in (("E", width), ("S", height), ("NE", width * height)):
            with self.subTest(direction=name):
                agent = make_agent("D01", "D", (2, 3), direction_pattern(name))
                world = make_world(width, height, [agent])
                visited = set()
                for _ in range(laps):
                    MovementHandler.move_agent(agent, world)
                    visited.add(agent.posicao)
                self.assertEqual(agent.posicao, (2, 3))
                self.assertEqual(len(visited), laps)


class RandomMovementTest(SimulationTestCase):
    def test_draws_the_direction_with_the_pattern_as_weights(self):
        pattern = [0.1, 0.2, 0.0, 0.0, 0.3, 0.0, 0.0, 0.0, 0.4]
        agent = make_agent("R01", "R", (5, 5), pattern)
        generator = RecordingChoices(picked_index=4)

        with mock.patch.object(movement_module, "random", generator):
            MovementHandler.move_agent(agent, make_world(10, 10, [agent]))

        self.assertEqual(generator.calls, [(list(DIRECTION_VECTORS), pattern, 1)])
        self.assertEqual(agent.posicao, (4, 5))

    def test_one_hot_random_agent_always_takes_that_direction(self):
        random.seed(2)
        for index, name in enumerate(DIRECTION_NAMES):
            with self.subTest(direction=name):
                agent = make_agent("R01", "R", (5, 5), one_hot(index))
                world = make_world(10, 10, [agent])
                for _ in range(30):
                    before = agent.posicao
                    MovementHandler.move_agent(agent, world)
                    self.assertEqual(step_between(before, agent.posicao, 10, 10), DIRECTION_VECTORS[index])

    def test_directions_with_zero_weight_are_never_taken(self):
        random.seed(4)
        pattern = [0, 0, 0.5, 0, 0, 0, 0.5, 0, 0]
        agent = make_agent("R01", "R", (5, 5), pattern)
        world = make_world(10, 10, [agent])
        steps = set()

        for _ in range(300):
            before = agent.posicao
            MovementHandler.move_agent(agent, world)
            steps.add(step_between(before, agent.posicao, 10, 10))

        self.assertEqual(steps, {(0, -1), (0, 1)})

    def test_frequencies_follow_the_pattern(self):
        random.seed(6)
        pattern = [0.6, 0, 0, 0, 0.3, 0, 0, 0, 0.1]
        agent = make_agent("R01", "R", (5, 5), pattern)
        world = make_world(10, 10, [agent])
        counts = {}

        for _ in range(3000):
            before = agent.posicao
            MovementHandler.move_agent(agent, world)
            step = step_between(before, agent.posicao, 10, 10)
            counts[step] = counts.get(step, 0) + 1

        self.assertAlmostEqual(counts[(1, 0)] / 3000, 0.6, delta=0.04)
        self.assertAlmostEqual(counts[(-1, 0)] / 3000, 0.3, delta=0.04)
        self.assertAlmostEqual(counts[(0, 0)] / 3000, 0.1, delta=0.03)

    def test_unknown_type_does_not_move(self):
        agent = make_agent("Z01", "Z", (2, 2), direction_pattern("E"))

        MovementHandler.move_agent(agent, make_world(5, 5, [agent]))
        MovementHandler.move_agent_true_rng(agent, make_world(5, 5, [agent]))

        self.assertEqual(agent.posicao, (2, 2))


class MoveAllAgentsTest(SimulationTestCase):
    def test_moves_every_agent_exactly_once(self):
        agents = [make_agent(f"D0{index}", "D", (index * 2, 0), direction_pattern("S")) for index in range(4)]
        world = make_world(10, 10, agents)

        MovementHandler.move_all_agents(world)

        self.assertEqual([agent.posicao for agent in agents], [(0, 1), (2, 1), (4, 1), (6, 1)])

    def test_true_rng_version_moves_every_agent_exactly_once(self):
        agents = [make_agent(f"D0{index}", "D", (index * 2, 0), direction_pattern("SE")) for index in range(3)]
        world = make_world(10, 10, agents)

        MovementHandler.move_all_agents_true_rng(world)

        self.assertEqual([agent.posicao for agent in agents], [(1, 1), (3, 1), (5, 1)])

    def test_empty_world_is_fine(self):
        world = make_world()

        MovementHandler.move_all_agents(world)
        MovementHandler.move_all_agents_true_rng(world)

        self.assertEqual(world.agentes, [])


class TrueRngMovementTest(SimulationTestCase):
    def test_random_agent_draws_from_the_true_rng_generator(self):
        pattern = [0.25, 0, 0.25, 0, 0.25, 0, 0.25, 0, 0]
        agent = make_agent("R01", "R", (0, 0), pattern)
        generator = RecordingChoices(picked_index=2)

        with mock.patch.object(true_rng, "get_generator", return_value=generator), \
                mock.patch("random.choices", side_effect=AssertionError("module random used")):
            MovementHandler.move_agent_true_rng(agent, make_world(6, 6, [agent]))

        self.assertEqual(generator.calls, [(list(DIRECTION_VECTORS), pattern, 1)])
        self.assertEqual(agent.posicao, (0, 5))

    def test_same_stream_gives_the_same_moves_as_the_pseudo_random_version(self):
        def build():
            return make_world(8, 8, [
                make_agent(f"R0{index}", "R", (index, index), [0.2, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1])
                for index in range(5)
            ] + [make_agent("D01", "D", (4, 0), direction_pattern("W"))])

        plain = build()
        random.seed(9)
        for _ in range(20):
            MovementHandler.move_all_agents(plain)

        hardware = build()
        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(9)):
            for _ in range(20):
                MovementHandler.move_all_agents_true_rng(hardware)

        self.assertEqual(snapshot(hardware.agentes), snapshot(plain.agentes))


if __name__ == "__main__":
    unittest.main()
