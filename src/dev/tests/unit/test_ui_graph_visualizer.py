import math
import unittest
from unittest import mock

import matplotlib
import numpy

matplotlib.use("Agg", force=True)

from matplotlib import pyplot
from matplotlib.figure import Figure
from PIL import Image

from dev.tests.support import direction_pattern, make_agent, make_world
from ui.charts.graph_visualizer import GraphVisualizer

LABELS = ["E", "NE", "N", "NW", "W", "SW", "S", "SE", "X"]


def history_world():
    world = make_world(5, 5, [
        make_agent("D01", "D", (0, 0), direction_pattern("E")),
        make_agent("R01", "R", (1, 1), [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0]),
        make_agent("R02", "R", (2, 2), [0.2, 0.2, 0.2, 0.2, 0.2, 0, 0, 0, 0]),
    ])
    world.estados = []
    for step in range(4):
        world.agentes[1].padrao_movimento = [0.5 - 0.1 * step, 0.5 + 0.1 * step, 0, 0, 0, 0, 0, 0, 0]
        world.estados.append([agent.clone() for agent in world.agentes])
    return world


class ChartTestCase(unittest.TestCase):
    def setUp(self):
        context = matplotlib.rc_context({"figure.dpi": 100, "savefig.dpi": "figure"})
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.addCleanup(pyplot.close, "all")


class BackendTest(unittest.TestCase):
    def test_charts_render_off_screen(self):
        self.assertEqual(pyplot.get_backend().lower(), "agg")


class ShowImagesTest(ChartTestCase):
    def test_returns_one_image_per_agent_and_closes_its_figures(self):
        images = GraphVisualizer.show_images(history_world())

        self.assertEqual(len(images), 3)
        for image in images:
            self.assertIsInstance(image, Image.Image)
            self.assertEqual(image.size, (1000, 300))
        self.assertEqual(pyplot.get_fignums(), [])

    def test_regex_filter_selects_agents_by_name(self):
        world = history_world()

        with mock.patch.object(pyplot, "subplots", wraps=pyplot.subplots) as subplots:
            images = GraphVisualizer.show_images(world, agent_filter=r"R\d+")

        self.assertEqual(len(images), 2)
        self.assertEqual(subplots.call_count, 2)

    def test_callable_filter_receives_index_and_agent(self):
        seen = []

        def only_deterministic(index, agent):
            seen.append((index, agent.nome))
            return agent.tipo == "D"

        images = GraphVisualizer.show_images(history_world(), agent_filter=only_deterministic)

        self.assertEqual(len(images), 1)
        self.assertEqual(seen, [(0, "D01"), (1, "R01"), (2, "R02")])

    def test_unknown_filter_type_raises(self):
        with self.assertRaises(ValueError):
            GraphVisualizer.show_images(history_world(), agent_filter=42)

    def test_plots_the_requested_interval_and_directions(self):
        world = history_world()
        captured = []
        original_subplots = pyplot.subplots

        def capture(*args, **kwargs):
            figure, axes = original_subplots(*args, **kwargs)
            captured.append(axes)
            return figure, axes

        with mock.patch.object(pyplot, "subplots", side_effect=capture):
            GraphVisualizer.show_images(world, agent_filter="R01", interval=(1, 3), title="ignored",
                                        directions={"NE": 0, "N": 0, "NW": 0, "W": 0, "SW": 0, "S": 0, "SE": 0, "X": 0})

        axes = captured[0]
        self.assertEqual(axes.get_title(), "R01")
        self.assertEqual([line.get_label() for line in axes.get_lines()], ["E"])
        line = axes.get_lines()[0]
        self.assertEqual(list(line.get_xdata()), [2, 3, 4])
        for actual, expected in zip(line.get_ydata(), [0.4, 0.3, 0.2]):
            self.assertAlmostEqual(actual, expected)


class AgentFigureTest(ChartTestCase):
    def test_builds_a_figure_with_one_line_per_direction(self):
        world = history_world()

        figure = GraphVisualizer._criar_figura_agente(world, "R02")

        self.assertIsInstance(figure, Figure)
        self.assertEqual(len(figure.axes), 1)
        axes = figure.axes[0]
        self.assertEqual(axes.get_title(), "R02")
        lines = axes.get_lines()
        self.assertEqual([line.get_label() for line in lines], LABELS)
        for index, line in enumerate(lines):
            self.assertEqual(list(line.get_xdata()), [1, 2, 3, 4])
            for value in line.get_ydata():
                if index < 5:
                    self.assertAlmostEqual(value, 0.2)
                else:
                    self.assertTrue(math.isnan(value))
        self.assertEqual(pyplot.get_fignums(), [])

    def test_update_reveals_the_first_frames_of_every_line(self):
        x = [1, 2, 3, 4]
        y = [[float(row * 9 + column) for column in range(9)] for row in range(4)]
        lines = [mock.Mock() for _ in range(9)]

        returned = GraphVisualizer.update(2, x, numpy.array(y), lines)

        self.assertIs(returned, lines)
        for index, line in enumerate(lines):
            shown_x, shown_y = line.set_data.call_args.args
            self.assertEqual(list(shown_x), [1, 2])
            self.assertEqual(list(shown_y), [index, 9 + index])


if __name__ == "__main__":
    unittest.main()
