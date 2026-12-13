from tgbot.core.contracts import CorePlan, PlannedToolCall
from tgbot.core.intelligence import IntelligenceCore
from tgbot.domain.results import PendingInput
import unittest

class IntelligenceCoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_core_module_can_be_imported(self):
        self.assertTrue(callable(IntelligenceCore))
    async def test_plan_contract_rejects_steps_with_pending_input(self):
        pending = PendingInput(
            field="destination",
            prompt="Where should I send it?",
            expected_schema={"type": "string"},
        )
        with self.assertRaises(ValueError):
            CorePlan(
                steps=(
                    PlannedToolCall(
                        step_id="step-1",
                        tool_name="sample.read",
                        arguments={},
                    ),
                ),
                pending_input=pending,
            )
if __name__ == "__main__":
    unittest.main()
