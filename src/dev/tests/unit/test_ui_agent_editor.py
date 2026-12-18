import random
import tkinter
import unittest
from types import SimpleNamespace
from unittest import mock

from dev.tests.support import (
    DIRECTION_NAMES, DIRECTION_VECTORS, PatternAssertions, make_agent, make_world, one_hot, random_pattern,
)
from lib.simulation import MovementHandler
from ui.dialogs.agent_dialog import TYPE_LABELS, AgentDialog, AgentDraft
from ui.widgets import direction_picker
from ui.widgets.direction_picker import ARROW_VECTORS, DIRECTIONS, TILE_LAYOUT, DirectionPicker, format_percent, parse_number


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


def picker_state(kind, active=(), custom=False, single="X", entries=None):
    entries = entries or {}
    state = SimpleNamespace(
        _kind=kind, _single=single, _active=set(active), _custom=custom, _custom_var=FakeVar(custom),
        _tiles={
            direction: SimpleNamespace(entry_var=FakeVar(entries.get(direction, "")), focus_entry=mock.Mock())
            for direction in DIRECTIONS
        },
        _exact_values={}, _refresh=mock.Mock(), _notify=mock.Mock(),
    )
    state._custom_total = lambda exclude=None: DirectionPicker._custom_total(state, exclude)
    return state


def entry(text):
    return SimpleNamespace(get=lambda: text)


def dialog_state(x="", y="", delta_p="", agent=None, kind="R", initial_delta_p_text="", pattern=None):
    state = SimpleNamespace(
        _entry_x=entry(x), _entry_y=entry(y), _entry_delta_p=entry(delta_p), _agent=agent,
        _initial_delta_p_text=initial_delta_p_text, _kind_var=FakeVar(kind),
        _spawner=SimpleNamespace(world=make_world(8, 5)),
        _picker=SimpleNamespace(get_pattern=lambda: list(pattern or one_hot(8))),
    )
    state._read_position = lambda: AgentDialog._read_position(state)
    state._read_delta_p = lambda: AgentDialog._read_delta_p(state)
    return state


class ImportSafetyTest(unittest.TestCase):
    def test_importing_the_editor_does_not_create_a_tk_root(self):
        self.assertIsNone(tkinter._default_root)


class TextHelpersTest(unittest.TestCase):
    def test_format_percent_drops_trailing_zeros(self):
        cases = [(50, "50"), (100.0, "100"), (12.5, "12.5"), (33.3333, "33.33"), (0, "0"), (0.001, "0"), (99.999, "100")]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(format_percent(value), expected)

    def test_parse_number_accepts_comma_and_spaces(self):
        self.assertEqual(parse_number("0,25"), 0.25)
        self.assertEqual(parse_number("  12.5 "), 12.5)
        self.assertEqual(parse_number("-3"), -3.0)
        for text in ("", "abc", "1,2,3"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_number(text)


class DirectionLayoutTest(unittest.TestCase):
    def test_direction_order_matches_the_simulation(self):
        self.assertEqual(DIRECTIONS, DIRECTION_NAMES)
        for index, name in enumerate(DIRECTIONS):
            with self.subTest(direction=name):
                agent = make_agent("D01", "D", (4, 4), one_hot(index))
                MovementHandler.move_agent(agent, make_world(9, 9, [agent]))
                dx, dy = ARROW_VECTORS.get(name, (0, 0))
                self.assertEqual(agent.posicao, (4 + dx, 4 + dy))
                self.assertEqual((dx, dy), DIRECTION_VECTORS[index])

    def test_tiles_form_a_compass_around_stay(self):
        self.assertEqual(sorted(direction for direction, _, _ in TILE_LAYOUT), sorted(DIRECTIONS))
        self.assertEqual(len({(row, column) for _, row, column in TILE_LAYOUT}), 9)
        for direction, row, column in TILE_LAYOUT:
            with self.subTest(direction=direction):
                self.assertEqual((column - 1, row - 1), ARROW_VECTORS.get(direction, (0, 0)))

    def test_labels_and_colors_cover_both_agent_types(self):
        self.assertEqual(TYPE_LABELS, {"R": "Random", "D": "Deterministic"})
        self.assertEqual(set(direction_picker.AGENT_COLORS), {"R", "D"})
        self.assertEqual(set(direction_picker.PALETTES), {"R", "D"})


class PickerPatternTest(PatternAssertions, unittest.TestCase):
    def test_deterministic_pattern_is_one_hot(self):
        self.assertEqual(DirectionPicker.get_pattern(picker_state("D", single="SW")), one_hot(5))

    def test_random_pattern_splits_evenly_between_active_directions(self):
        pattern = DirectionPicker.get_pattern(picker_state("R", active={"E", "N", "X"}))

        self.assertPatternAlmostEqual(pattern, [1 / 3, 0, 1 / 3, 0, 0, 0, 0, 0, 1 / 3])
        self.assertValidPattern(pattern)

    def test_random_pattern_needs_an_active_direction(self):
        with self.assertRaises(ValueError):
            DirectionPicker.get_pattern(picker_state("R"))

    def test_custom_weights_are_read_and_normalized(self):
        cases = [
            ({"E": "30", "N": "70,0"}, [0.3, 0, 0.7, 0, 0, 0, 0, 0, 0]),
            ({"E": "1", "N": "3"}, [0.25, 0, 0.75, 0, 0, 0, 0, 0, 0]),
            ({"E": "", "N": "40"}, [0, 0, 1.0, 0, 0, 0, 0, 0, 0]),
        ]
        for entries, expected in cases:
            with self.subTest(entries=entries):
                state = picker_state("R", active=set(entries), custom=True, entries=entries)
                self.assertPatternAlmostEqual(DirectionPicker.get_pattern(state), expected)

    def test_invalid_custom_weights_raise(self):
        for entries in ({"E": "abc", "N": "50"}, {"E": "-10", "N": "110"}, {"E": "0", "N": ""}):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                DirectionPicker.get_pattern(picker_state("R", active=set(entries), custom=True, entries=entries))

    def test_has_selection(self):
        self.assertTrue(DirectionPicker.has_selection(picker_state("D")))
        self.assertTrue(DirectionPicker.has_selection(picker_state("R", active={"S"})))
        self.assertFalse(DirectionPicker.has_selection(picker_state("R")))


class PickerLoadPatternTest(PatternAssertions, unittest.TestCase):
    def test_deterministic_agent_selects_the_direction_it_will_move_to(self):
        for pattern in (one_hot(3), [0, 0, 0.5, 0, 0, 0, 0.5, 0, 0], [1 / 9] * 9):
            with self.subTest(pattern=pattern):
                state = picker_state("D")
                DirectionPicker.load_pattern(state, pattern)
                agent = make_agent("D01", "D", (4, 4), pattern)
                MovementHandler.move_agent(agent, make_world(9, 9, [agent]))
                self.assertEqual(ARROW_VECTORS.get(state._single, (0, 0)), (agent.posicao[0] - 4, agent.posicao[1] - 4))
                state._refresh.assert_called_once_with()

    def test_even_random_pattern_is_loaded_as_a_plain_selection(self):
        state = picker_state("R")

        DirectionPicker.load_pattern(state, [0.5, 0, 0, 0, 0.5, 0, 0, 0, 0])

        self.assertEqual(state._active, {"E", "W"})
        self.assertFalse(state._custom)
        self.assertFalse(state._custom_var.get())
        self.assertEqual(DirectionPicker.get_pattern(state), [0.5, 0, 0, 0, 0.5, 0, 0, 0, 0])

    def test_uneven_random_pattern_round_trips_through_the_editor(self):
        generator = random.Random(31)
        for _ in range(20):
            pattern = random_pattern(generator)
            pattern[generator.randrange(9)] = 0.0
            total = sum(pattern)
            pattern = [value / total for value in pattern]
            state = picker_state("R")

            DirectionPicker.load_pattern(state, pattern)

            self.assertTrue(state._custom)
            self.assertEqual(len(state._active), 8)
            for direction in state._active:
                expected_text = format_percent(pattern[DIRECTIONS.index(direction)] * 100)
                self.assertEqual(state._tiles[direction].entry_var.get(), expected_text)
            self.assertPatternAlmostEqual(DirectionPicker.get_pattern(state), pattern, tolerance=1e-12)

    def test_edited_entry_replaces_the_exact_value(self):
        state = picker_state("R")
        DirectionPicker.load_pattern(state, [0.2, 0.8, 0, 0, 0, 0, 0, 0, 0])

        state._tiles["NE"].entry_var.set("20")

        self.assertPatternAlmostEqual(DirectionPicker.get_pattern(state), [0.5, 0.5, 0, 0, 0, 0, 0, 0, 0])

    def test_all_zero_random_pattern_turns_every_direction_on(self):
        state = picker_state("R")

        DirectionPicker.load_pattern(state, [0.0] * 9)

        self.assertEqual(state._active, set(DIRECTIONS))
        self.assertPatternAlmostEqual(DirectionPicker.get_pattern(state), [1 / 9] * 9)


class PickerEditingTest(unittest.TestCase):
    def test_custom_total_and_validity(self):
        state = picker_state("R", active={"E", "N", "S"}, custom=True, entries={"E": "25", "N": "12,5", "S": ""})

        self.assertEqual(DirectionPicker._custom_total(state), 37.5)
        self.assertEqual(DirectionPicker._custom_total(state, exclude="E"), 12.5)
        self.assertTrue(DirectionPicker._custom_values_are_valid(state))

        state._tiles["S"].entry_var.set("x")
        self.assertEqual(DirectionPicker._custom_total(state), 37.5)
        self.assertFalse(DirectionPicker._custom_values_are_valid(state))

        state._tiles["S"].entry_var.set("-1")
        self.assertFalse(DirectionPicker._custom_values_are_valid(state))

    def test_toggle_on_a_deterministic_agent_moves_the_choice(self):
        state = picker_state("D", single="E")

        DirectionPicker._toggle(state, "NW")

        self.assertEqual(state._single, "NW")
        state._notify.assert_called_once_with()

    def test_toggle_on_a_random_agent_switches_the_direction(self):
        state = picker_state("R", active={"E"})

        DirectionPicker._toggle(state, "S")
        self.assertEqual(state._active, {"E", "S"})
        DirectionPicker._toggle(state, "E")
        self.assertEqual(state._active, {"S"})

    def test_new_custom_direction_receives_the_missing_percentage(self):
        state = picker_state("R", active={"E", "N"}, custom=True, entries={"E": "30", "N": "45"})

        DirectionPicker._toggle(state, "W")

        self.assertEqual(state._tiles["W"].entry_var.get(), "25")
        state._tiles["W"].focus_entry.assert_called_once_with()

    def test_switching_to_custom_starts_from_an_even_split(self):
        state = picker_state("R", active={"E", "N", "X"})
        state._custom_var.set(True)

        DirectionPicker._handle_custom_switch(state)

        self.assertTrue(state._custom)
        self.assertEqual({state._tiles[direction].entry_var.get() for direction in ("E", "N", "X")}, {"33.33"})


class AgentDialogValuesTest(unittest.TestCase):
    def test_position_is_optional_but_must_be_complete_and_inside_the_world(self):
        self.assertIsNone(AgentDialog._read_position(dialog_state()))
        self.assertEqual(AgentDialog._read_position(dialog_state(x=" 7 ", y="4")), (7, 4))
        self.assertEqual(AgentDialog._read_position(dialog_state(x="0", y="0")), (0, 0))
        for x, y in (("3", ""), ("", "2"), ("a", "1"), ("1.5", "1"), ("8", "0"), ("0", "5"), ("-1", "0")):
            with self.subTest(x=x, y=y), self.assertRaises(ValueError):
                AgentDialog._read_position(dialog_state(x=x, y=y))

    def test_delta_p_for_a_new_agent(self):
        self.assertIsNone(AgentDialog._read_delta_p(dialog_state()))
        self.assertEqual(AgentDialog._read_delta_p(dialog_state(delta_p="0,05")), 0.05)
        self.assertEqual(AgentDialog._read_delta_p(dialog_state(delta_p="0")), 0.0)
        for text in ("abc", "-0.1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                AgentDialog._read_delta_p(dialog_state(delta_p=text))

    def test_delta_p_for_an_existing_agent(self):
        agent = make_agent("R01", "R", (1, 1), delta_p=0.123456789)

        unchanged = dialog_state(delta_p="0.1235", agent=agent, initial_delta_p_text="0.1235")
        self.assertEqual(AgentDialog._read_delta_p(unchanged), 0.123456789)

        edited = dialog_state(delta_p="0.2", agent=agent, initial_delta_p_text="0.1235")
        self.assertEqual(AgentDialog._read_delta_p(edited), 0.2)

        with self.assertRaises(ValueError):
            AgentDialog._read_delta_p(dialog_state(delta_p="", agent=agent, initial_delta_p_text="0.1235"))

    def test_collect_builds_a_draft_for_a_new_agent(self):
        state = dialog_state(x="2", y="3", delta_p="0.4", kind="D", pattern=one_hot(2))

        self.assertEqual(AgentDialog._collect(state), AgentDraft(kind="D", position=(2, 3), delta_p=0.4, pattern=one_hot(2)))

    def test_collect_keeps_type_and_position_of_an_existing_agent(self):
        agent = make_agent("R04", "R", [6, 1], delta_p=0.03)
        state = dialog_state(x="0", y="0", delta_p="0.03", agent=agent, kind="D", initial_delta_p_text="0.03")

        draft = AgentDialog._collect(state)

        self.assertEqual((draft.kind, draft.position, draft.delta_p), ("R", (6, 1), 0.03))


if __name__ == "__main__":
    unittest.main()
