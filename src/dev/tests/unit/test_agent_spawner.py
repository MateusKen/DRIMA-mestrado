import random
import unittest
from unittest import mock

from dev.tests.support import (
    SimulationTestCase, direction_pattern, make_agent, make_world, snapshot, toroidal_distance,
)
from lib.io import true_rng
from lib.simulation import AgentSpawner


def filled_world(width, height, free=()):
    agents = [
        make_agent(f"D{x:02d}{y:02d}", "D", (x, y), direction_pattern("X"))
        for x in range(width) for y in range(height) if (x, y) not in free
    ]
    return make_world(width, height, agents)


class NextNameTest(SimulationTestCase):
    def test_first_agent_of_each_type_is_number_one(self):
        spawner = AgentSpawner(make_world())

        self.assertEqual(spawner._get_next_name("R"), "R01")
        self.assertEqual(spawner._get_next_name("D"), "D01")

    def test_continues_after_the_highest_number_of_the_same_type(self):
        world = make_world(agents=[
            make_agent("R01", "R", (0, 0)), make_agent("R07", "R", (1, 0)), make_agent("R03", "R", (2, 0)),
            make_agent("D12", "D", (3, 0)),
        ])
        spawner = AgentSpawner(world)

        self.assertEqual(spawner._get_next_name("R"), "R08")
        self.assertEqual(spawner._get_next_name("D"), "D13")

    def test_ignores_names_that_do_not_follow_the_pattern(self):
        world = make_world(agents=[
            make_agent("R5x", "R", (0, 0)), make_agent("XR09", "R", (1, 0)), make_agent("R", "R", (2, 0)),
            make_agent("D44", "D", (3, 0)), make_agent("r20", "R", (4, 0)),
        ])

        self.assertEqual(AgentSpawner(world)._get_next_name("R"), "R01")

    def test_numbers_grow_past_two_digits(self):
        world = make_world(agents=[make_agent("R99", "R", (0, 0)), make_agent("D007", "D", (1, 0))])
        spawner = AgentSpawner(world)

        self.assertEqual(spawner._get_next_name("R"), "R100")
        self.assertEqual(spawner._get_next_name("D"), "D08")


class FindFreeSpotTest(SimulationTestCase):
    def test_free_start_is_returned(self):
        spawner = AgentSpawner(make_world(5, 5, [make_agent("R01", "R", (1, 1))]))

        self.assertEqual(spawner.find_free_spot((3, 2)), (3, 2))

    def test_start_outside_the_grid_wraps_around(self):
        spawner = AgentSpawner(make_world(10, 6))

        self.assertEqual(spawner.find_free_spot((-1, 13)), (9, 1))
        self.assertEqual(spawner.find_free_spot((10, 6)), (0, 0))

    def test_occupied_start_gives_an_adjacent_cell(self):
        spawner = AgentSpawner(make_world(5, 5, [make_agent("R01", "R", (2, 2))]))

        spot = spawner.find_free_spot((2, 2))

        self.assertEqual(toroidal_distance(spot, (2, 2), 5, 5), 1)

    def test_full_world_has_no_free_spot(self):
        for width, height in ((1, 1), (3, 3), (4, 2)):
            with self.subTest(size=(width, height)):
                self.assertIsNone(AgentSpawner(filled_world(width, height)).find_free_spot((0, 0)))

    def test_finds_the_last_free_cell_anywhere_in_the_grid(self):
        for width, height in ((7, 3), (3, 7), (6, 6), (1, 5), (2, 1)):
            for free in ((width - 1, height - 1), (width // 2, height // 2), (0, height - 1)):
                with self.subTest(size=(width, height), free=free):
                    spawner = AgentSpawner(filled_world(width, height, free={free}))
                    self.assertEqual(spawner.find_free_spot((0, 0)), free)

    def test_returns_one_of_the_nearest_free_cells(self):
        generator = random.Random(15)
        for _ in range(60):
            width, height = generator.randint(2, 9), generator.randint(2, 9)
            cells = [(x, y) for x in range(width) for y in range(height)]
            occupied = set(generator.sample(cells, generator.randint(1, len(cells) - 1)))
            world = make_world(width, height, [
                make_agent(f"D{index:03d}", "D", cell) for index, cell in enumerate(sorted(occupied))
            ])
            start = generator.choice(sorted(occupied))

            spot = AgentSpawner(world).find_free_spot(start)

            self.assertNotIn(spot, occupied)
            nearest = min(toroidal_distance(start, cell, width, height) for cell in cells if cell not in occupied)
            self.assertEqual(toroidal_distance(start, spot, width, height), nearest)


class SpawnTest(SimulationTestCase):
    def test_adds_a_named_agent_with_the_given_values(self):
        world = make_world(6, 6, [make_agent("R01", "R", (0, 0))])
        pattern = direction_pattern("W")

        agent = AgentSpawner(world).spawn("R", pattern, (4, 5), 0.07)

        self.assertIs(world.agentes[-1], agent)
        self.assertEqual(snapshot([agent]), [("R02", "R", (4, 5), pattern, 0.07)])

    def test_occupied_position_moves_the_new_agent_to_a_free_cell(self):
        world = make_world(6, 6, [make_agent("D01", "D", (3, 3))])

        agent = AgentSpawner(world).spawn("D", direction_pattern("E"), (3, 3), 0.5)

        self.assertNotEqual(agent.posicao, (3, 3))
        self.assertEqual(toroidal_distance(agent.posicao, (3, 3), 6, 6), 1)

    def test_full_world_raises_and_keeps_the_agents(self):
        world = filled_world(2, 2)
        before = snapshot(world.agentes)

        with self.assertRaises(RuntimeError):
            AgentSpawner(world).spawn("R", direction_pattern("X"), (0, 0), 0.1)

        self.assertEqual(snapshot(world.agentes), before)


class SpawnRandomlyTest(SimulationTestCase):
    def test_random_type_pattern_position_and_delta_p_are_valid(self):
        random.seed(16)
        world = make_world(9, 7)
        spawner = AgentSpawner(world)

        agents = [spawner.spawn_randomly() for _ in range(40)]

        self.assertEqual({agent.tipo for agent in agents}, {"D", "R"})
        for agent in agents:
            self.assertTrue(0 <= agent.posicao[0] < 9 and 0 <= agent.posicao[1] < 7)
            self.assertValidPattern(agent.padrao_movimento)
            if agent.tipo == "D":
                self.assertEqual(sorted(agent.padrao_movimento)[-2:], [0.0, 1.0])
                self.assertTrue(0.1 <= agent.delta_p <= 0.9)
            else:
                self.assertTrue(all(value > 0 for value in agent.padrao_movimento))
                self.assertTrue(0.01 <= agent.delta_p <= 0.1)

    def test_names_and_positions_are_unique_until_the_world_is_full(self):
        random.seed(17)
        world = make_world(5, 4)
        spawner = AgentSpawner(world)

        for _ in range(20):
            spawner.spawn_randomly()

        self.assertEqual(len({agent.nome for agent in world.agentes}), 20)
        self.assertEqual(len({agent.posicao for agent in world.agentes}), 20)
        with self.assertRaises(RuntimeError):
            spawner.spawn_randomly()
        self.assertEqual(len(world.agentes), 20)

    def test_explicit_arguments_are_kept(self):
        random.seed(18)
        pattern = [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0]

        agent = AgentSpawner(make_world(5, 5)).spawn_randomly("R", pattern, (2, 3), 0.33)

        self.assertEqual(snapshot([agent]), [("R01", "R", (2, 3), pattern, 0.33)])

    def test_other_types_get_a_random_pattern_and_the_fallback_delta_p(self):
        random.seed(19)

        agent = AgentSpawner(make_world(5, 5)).spawn_randomly("Z")

        self.assertEqual(agent.nome, "Z01")
        self.assertEqual(agent.delta_p, 0.1)
        self.assertValidPattern(agent.padrao_movimento)

    def test_true_rng_version_matches_the_pseudo_random_one_for_the_same_stream(self):
        plain_world, hardware_world = make_world(8, 8), make_world(8, 8)
        random.seed(20)
        for _ in range(12):
            AgentSpawner(plain_world).spawn_randomly()

        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(20)), \
                mock.patch("random.choice", side_effect=AssertionError("module random used")):
            for _ in range(12):
                AgentSpawner(hardware_world).spawn_randomly_true_rng()

        self.assertEqual(snapshot(hardware_world.agentes), snapshot(plain_world.agentes))

    def test_true_rng_version_keeps_explicit_arguments(self):
        with mock.patch.object(true_rng, "get_generator", return_value=random.Random(21)):
            agent = AgentSpawner(make_world(5, 5)).spawn_randomly_true_rng("D", direction_pattern("S"), (1, 1), 0.2)

        self.assertEqual(snapshot([agent]), [("D01", "D", (1, 1), direction_pattern("S"), 0.2)])


if __name__ == "__main__":
    unittest.main()
