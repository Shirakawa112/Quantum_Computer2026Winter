import unittest
from unittest.mock import patch

from qiskit_ibm_runtime.accounts.exceptions import AccountNotFoundError

from qiskit_aer import AerSimulator
from qiskit_ibm_runtime import Sampler
from qiskit_ibm_runtime.fake_provider import FakeMarrakesh

from shor_demo.algorithm import PHASE_REGISTER, factors_from_counts
from shor_demo.hardware import (
    _service,
    phase_peak_minimum,
    prepare_for_backend,
    significant_phase_counts,
)


class HardwarePreparationTests(unittest.TestCase):
    def test_token_is_passed_from_environment(self):
        with patch.dict("os.environ", {"QISKIT_IBM_TOKEN": "test-token"}, clear=True):
            with patch("shor_demo.hardware.QiskitRuntimeService") as service:
                _service(None)
                service.assert_called_once_with(token="test-token")

    def test_missing_account_has_actionable_error(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch("shor_demo.hardware.QiskitRuntimeService", side_effect=AccountNotFoundError()):
                with self.assertRaisesRegex(ValueError, "export QISKIT_IBM_TOKEN"):
                    _service(None)

    def test_stray_phase_does_not_count_as_hardware_signal(self):
        counts = {"0010101011": 1, "0000000000": 8}
        self.assertEqual(significant_phase_counts(counts, 1024, 10), {})
        counts["0010101011"] = 30
        self.assertEqual(significant_phase_counts(counts, 1024, 10), {"0010101011": 30})
        self.assertGreater(phase_peak_minimum(1024, 6), 16)

    def test_circuit_transpiles_for_ibm_backend(self):
        backend = FakeMarrakesh()
        circuit = prepare_for_backend(backend, 15, 2)
        unsupported = set(circuit.count_ops()) - set(backend.target.operation_names)
        self.assertEqual(unsupported, set())
        self.assertEqual(circuit.num_clbits, 8)

    def test_runtime_sampler_result_matches_phase_register(self):
        backend = AerSimulator()
        circuit = prepare_for_backend(backend, 15, 2)
        result = Sampler(mode=backend).run([circuit], shots=128).result()[0]
        counts = result.data[PHASE_REGISTER].get_counts()
        self.assertEqual(sum(counts.values()), 128)
        self.assertEqual(factors_from_counts(counts, 15, 2), (3, 5))


if __name__ == "__main__":
    unittest.main()
