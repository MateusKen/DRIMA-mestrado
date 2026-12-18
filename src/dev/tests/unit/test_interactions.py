import random
import unittest
from unittest import mock

from dev.tests.support import (
    DELTA_P_DET, DELTA_P_RAND, SimulationTestCase, additive_update, direction_pattern, make_agent,
    make_world, quiet, random_pattern, snapshot, uniform_pattern,
)
from lib.simulation import InteractionHandler


class FirstNeighborGenerator:
    def __init__(self):
        self.calls = 0

    def choice(self, sequence):
        self.calls += 1
        return sequence[0]


class HandleInteractionTest(SimulationTestCase):
    def test_deterministic_agent_never_changes(self):
        agent = make_agent("D01", "D", (0, 0), direction_pattern("E"))
        neighbor = make_agent("R01", "R", (1, 0), uniform_pattern())

        InteractionHandler.handle_interaction(agent, neighbor, 0.5)

        self.assertEqual(agent.padrao_movimento, direction_pattern("E"))

    def test_raises_only_the_weights_below_the_neighbor_and_normalizes(self):
        agent = make_agent("R01", "R", (0, 0), [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0])
        neighbor = make_agent("D01", "D", (1, 0), direction_pattern("N"))

        InteractionHandler.handle_interaction(agent, neighbor, 0.5)

        self.assertPatternAlmostEqual(agent.padrao_movimento, [1 / 3, 1 / 3, 1 / 3, 0, 0, 0, 0, 0, 0])

    def test_matches_the_additive_rule_on_random_patterns(self):
        generator = random.Random(21)
        for _ in range(50):
            pattern, neighbor_pattern = random_pattern(generator), random_pattern(generator)
            delta_p = generator.uniform(0.0, 1.0)
            agent = make_agent("R01", "R", (0, 0), pattern)
            neighbor = make_agent("R02", "R", (1, 0), neighbor_pattern)

            InteractionHandler.handle_interaction(agent, neighbor, delta_p)

            self.assertPatternAlmostEqual(agent.padrao_movimento, additive_update(pattern, neighbor_pattern, delta_p))
            self.assertValidPattern(agent.padrao_movimento)
            self.assertEqual(neighbor.padrao_movimento, neighbor_pattern)

    def test_equal_patterns_do_not_change(self):
        pattern = random_pattern(random.Random(4))
        agent = make_agent("R01", "R", (0, 0), pattern)
        neighbor = make_agent("R02", "R", (1, 0), pattern)

        InteractionHandler.handle_interaction(agent, neighbor, 0.3)

        self.assertPatternAlmostEqual(agent.padrao_movimento, pattern)

    def test_zero_delta_p_only_renormalizes(self):
        pattern = random_pattern(random.Random(8))
        agent = make_agent("R01", "R", (0, 0), pattern)
        neighbor = make_agent("D01", "D", (1, 0), direction_pattern("S"))

        InteractionHandler.handle_interaction(agent, neighbor, 0.0)

        self.assertPatternAlmostEqual(agent.padrao_movimento, pattern)

    def test_random_agent_moves_towards_a_one_hot_neighbor(self):
        agent = make_agent("R01", "R", (0, 0), uniform_pattern())
        neighbor = make_agent("D01", "D", (1, 0), direction_pattern("SE"))
        index = 7

        InteractionHandler.handle_interaction(agent, neighbor, 0.2)

        self.assertGreater(agent.padrao_movimento[index], 1 / 9)
        for other, value in enumerate(agent.padrao_movimento):
            if other != index:
                self.assertLess(value, 1 / 9)


class SelectDeltaPTest(SimulationTestCase):
    def test_global_mode_depends_on_the_neighbor_type(self):
        world = make_world(delta_p_mode="Global")
        deterministic = make_agent("D01", "D", (0, 0), delta_p=0.77)
        random_agent = make_agent("R01", "R", (0, 0), delta_p=0.77)

        self.assertEqual(InteractionHandler.select_delta_p(world, deterministic), DELTA_P_DET)
        self.assertEqual(InteractionHandler.select_delta_p(world, random_agent), DELTA_P_RAND)

    def test_local_mode_uses_the_neighbor_own_delta_p(self):
        world = make_world(delta_p_mode="Local")
        for kind, delta_p in (("D", 0.61), ("R", 0.04)):
            with self.subTest(kind=kind):
                neighbor = make_agent(f"{kind}01", kind, (0, 0), delta_p=delta_p)
                self.assertEqual(InteractionHandler.select_delta_p(world, neighbor), delta_p)

    def test_any_mode_other_than_local_behaves_as_global(self):
        neighbor = make_agent("D01", "D", (0, 0), delta_p=0.9)
        for mode in ("local", "LOCAL", "", "Vector"):
            with self.subTest(mode=mode):
                self.assertEqual(InteractionHandler.select_delta_p(make_world(delta_p_mode=mode), neighbor), DELTA_P_DET)


class HandleAllInteractionsTest(SimulationTestCase):
    def test_empty_world_does_nothing(self):
        world = make_world()
        generator = FirstNeighborGenerator()

        InteractionHandler.handle_all_interactions(world, rng=generator)

        self.assertEqual(world.agentes, [])
        self.assertEqual(generator.calls, 0)

    def test_world_with_only_deterministic_agents_draws_nothing(self):
        world = make_world(3, 3, [make_agent(f"D0{index}", "D", (index, 0), direction_pattern("N")) for index in range(3)])
        before = snapshot(world.agentes)
        generator = FirstNeighborGenerator()

        InteractionHandler.handle_all_interactions(world, rng=generator)

        self.assertEqual(snapshot(world.agentes), before)
        self.assertEqual(generator.calls, 0)

    def test_two_random_neighbors_both_read_the_previous_state(self):
        generator = random.Random(30)
        first_pattern, second_pattern = random_pattern(generator), random_pattern(generator)
        first = make_agent("R01", "R", (0, 0), first_pattern)
        second = make_agent("R02", "R", (1, 1), second_pattern)
        world = make_world(6, 6, [first, second])

        InteractionHandler.handle_all_interactions(world, rng=FirstNeighborGenerator())

        self.assertPatternAlmostEqual(first.padrao_movimento, additive_update(first_pattern, second_pattern, DELTA_P_RAND))
        self.assertPatternAlmostEqual(second.padrao_movimento, additive_update(second_pattern, first_pattern, DELTA_P_RAND))

    def test_interaction_does_not_move_anybody(self):
        world = make_world(6, 6, [
            make_agent("R01", "R", (0, 0), random_pattern(random.Random(1))),
            make_agent("D01", "D", (1, 0), direction_pattern("E")),
        ])

        InteractionHandler.handle_all_interactions(world, rng=random.Random(0))

        self.assertEqual([agent.posicao for agent in world.agentes], [(0, 0), (1, 0)])

    def test_default_generator_is_the_random_module(self):
        world = make_world(4, 4, [make_agent("R01", "R", (0, 0)), make_agent("R02", "R", (1, 0))])

        with mock.patch("random.choice", side_effect=lambda sequence: sequence[0]) as choice:
            InteractionHandler.handle_all_interactions(world)

        self.assertEqual(choice.call_count, 2)

    def test_same_seed_gives_the_same_result(self):
        def run(seed):
            world = make_world(4, 4, [
                make_agent(f"R0{index}", "R", (index % 2, index // 2), random_pattern(random.Random(index)))
                for index in range(4)
            ] + [make_agent("D01", "D", (1, 1), direction_pattern("W"))])
            InteractionHandler.handle_all_interactions(world, rng=random.Random(seed))
            return snapshot(world.agentes)

        self.assertEqual(run(3), run(3))


class LegacyHandleAllInteractionsTest(SimulationTestCase):
    def test_random_agents_interact_with_every_deterministic_neighbor_in_turn(self):
        agent_pattern = random_pattern(random.Random(12))
        agent = make_agent("R01", "R", (2, 2), agent_pattern)
        east = make_agent("D01", "D", (3, 2), direction_pattern("E"))
        north = make_agent("D02", "D", (2, 1), direction_pattern("N"))
        random_neighbor = make_agent("R02", "R", (1, 3), random_pattern(random.Random(13)))
        world = make_world(6, 6, [agent, east, north, random_neighbor])
        neighbor_before = list(random_neighbor.padrao_movimento)

        with quiet() as output:
            InteractionHandler.handle_all_interactions_2(world, 0.2)

        expected = additive_update(additive_update(agent_pattern, east.padrao_movimento, 0.2), north.padrao_movimento, 0.2)
        self.assertPatternAlmostEqual(agent.padrao_movimento, expected)
        self.assertEqual(east.padrao_movimento, direction_pattern("E"))
        self.assertEqual(north.padrao_movimento, direction_pattern("N"))
        self.assertEqual(random_neighbor.padrao_movimento, neighbor_before)
        self.assertEqual(output.getvalue().splitlines(), ["R01 <- D01", "R01 <- D02"])


if __name__ == "__main__":
    unittest.main()
