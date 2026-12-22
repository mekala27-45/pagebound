"""Checkpoint durability is explicit on both entry paths."""
from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pagebound import graph
from pagebound.identity import ContractError


class GraphDurabilityTests(unittest.TestCase):
    def setUp(self):
        self.state = {"run_id": "fixture", "bindings_digest": "a" * 64}
        self.config = {"configurable": {"thread_id": "fixture"}}
        self.compiled = Mock()
        self.compiled.invoke.return_value = {"result": {"fixture": True}}
        store = patch.object(graph, "checkpoint_store",
                             return_value=nullcontext(object()))
        builder = patch.object(graph, "graph_builder")
        self.addCleanup(store.stop)
        self.addCleanup(builder.stop)
        store.start()
        builder.start().return_value.compile.return_value = self.compiled

    def run_graph(self, values, next_steps):
        self.compiled.get_state.return_value = SimpleNamespace(
            values=values, next=next_steps)
        return graph.run({"admit": object()}, self.state, "fixture")

    def test_fresh_invocation_persists_each_checkpoint_before_next_stage(self):
        result = self.run_graph({}, ())
        self.assertEqual(result, self.compiled.invoke.return_value)
        self.compiled.invoke.assert_called_once_with(
            self.state, self.config, durability="sync")

    def test_resume_persists_each_checkpoint_before_next_stage(self):
        result = self.run_graph(dict(self.state), ("infer",))
        self.assertEqual(result, self.compiled.invoke.return_value)
        self.compiled.invoke.assert_called_once_with(
            None, self.config, durability="sync")

    def test_completed_and_stale_graphs_do_not_invoke(self):
        completed = {**self.state, "result": {"fixture": True}}
        self.assertEqual(self.run_graph(completed, ()), completed)
        with self.assertRaisesRegex(ContractError, "Stale graph generation"):
            self.run_graph({**self.state, "bindings_digest": "b" * 64},
                           ("infer",))
        self.compiled.invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
