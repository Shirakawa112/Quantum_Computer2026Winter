"""Submit the Shor order-finding circuit to a physical IBM Quantum backend.

No credentials are stored in this project. Configure a Qiskit account or set
QISKIT_IBM_TOKEN in the environment before submitting a job.
"""

import argparse
import math
import os

from qiskit.transpiler import generate_preset_pass_manager
from qiskit_ibm_runtime import QiskitRuntimeService, Sampler
from qiskit_ibm_runtime.accounts.exceptions import AccountNotFoundError

from .algorithm import (
    DEFAULT_A,
    DEFAULT_N,
    PHASE_REGISTER,
    build_order_finding_circuit,
    control_qubits,
    factors_from_counts,
    validate_inputs,
    work_qubits,
)


DEEP_CIRCUIT_WARNING = 1000
DISPLAY_OUTCOMES = 20


def prepare_for_backend(
    backend, n: int = DEFAULT_N, a: int = DEFAULT_A,
    phase_qubits: int | None = None,
    target_qubits: int | None = None,
):
    """Build and transpile the circuit to the selected backend's ISA."""
    circuit = build_order_finding_circuit(n, a, phase_qubits, target_qubits)
    if circuit.num_qubits > backend.num_qubits:
        raise ValueError(
            f"{backend.name} has {backend.num_qubits} qubits; {circuit.num_qubits} are required"
        )
    pass_manager = generate_preset_pass_manager(
        optimization_level=2, backend=backend, seed_transpiler=42
    )
    return pass_manager.run(circuit)


def _service(instance: str | None):
    options = {}
    token = os.environ.get("QISKIT_IBM_TOKEN")
    if token:
        options["token"] = token
    if instance:
        options["instance"] = instance
    try:
        return QiskitRuntimeService(**options)
    except AccountNotFoundError as error:
        raise ValueError(
            "IBM Quantum account not found. After entering the token, run "
            "'export QISKIT_IBM_TOKEN' in the same terminal, or configure a saved account."
        ) from error


def _select_backend(service, name: str | None, required_qubits: int):
    if name:
        backend = service.backend(name)
        if backend.configuration().simulator:
            raise ValueError(f"{name} is a simulator; select a physical backend")
        if not backend.status().operational:
            raise ValueError(f"{name} is not operational")
        if backend.num_qubits < required_qubits:
            raise ValueError(f"{name} has {backend.num_qubits} qubits; {required_qubits} are required")
        return backend
    return service.least_busy(
        min_num_qubits=required_qubits, operational=True, simulator=False
    )


def phase_peak_minimum(shots: int, phase_qubits: int) -> int:
    """Conservative count threshold above uniform-background fluctuations."""
    uniform_mean = shots / (2**phase_qubits)
    return max(3, math.ceil(shots * 0.02),
               math.ceil(uniform_mean + 4 * math.sqrt(uniform_mean)))


def significant_phase_counts(
    counts: dict[str, int], shots: int, phase_qubits: int
) -> dict[str, int]:
    """Keep only clearly repeated outcomes before factor recovery.

    This conservative heuristic prevents a single stray bitstring in a
    nearly flat hardware distribution from being reported as a success.
    """
    minimum = phase_peak_minimum(shots, phase_qubits)
    return {bitstring: count for bitstring, count in counts.items() if count >= minimum}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run small-number Shor order finding on IBM Quantum")
    parser.add_argument("--n", "--N", dest="n", type=int, default=DEFAULT_N)
    parser.add_argument("--a", type=int, default=DEFAULT_A)
    parser.add_argument("--control-qubits", type=int, help="phase qubits (default: twice target width)")
    parser.add_argument("--work-qubits", type=int, help="work qubits (default: minimum for N)")
    parser.add_argument("--shots", type=int, default=1024)
    parser.add_argument("--backend", help="physical backend name (default: least busy)")
    parser.add_argument("--instance", help="IBM Quantum Platform instance CRN")
    parser.add_argument("--prepare-only", action="store_true", help="transpile without submitting")
    args = parser.parse_args()

    try:
        validate_inputs(args.n, args.a)
        width = control_qubits(args.n, args.control_qubits)
        work_width = work_qubits(args.n, args.work_qubits)
        if args.shots < 1:
            raise ValueError("shots must be positive")
        service = _service(args.instance)
        required_qubits = width + work_width
        backend = _select_backend(service, args.backend, required_qubits)
        isa_circuit = prepare_for_backend(backend, args.n, args.a,
                                          args.control_qubits, args.work_qubits)
    except ValueError as error:
        parser.error(str(error))

    two_qubit_depth = isa_circuit.depth(lambda inst: inst.operation.num_qubits == 2)
    two_qubit_gates = isa_circuit.size(lambda inst: inst.operation.num_qubits == 2)
    print(f"Backend: {backend.name}")
    print(f"N={args.n}, a={args.a}, control qubits={width}, "
          f"work qubits={work_width}, total={width + work_width}, shots={args.shots}")
    print(f"ISA depth={isa_circuit.depth()}, two-qubit depth={two_qubit_depth}, "
          f"two-qubit gates={two_qubit_gates}")
    print(f"ISA operations: {dict(isa_circuit.count_ops())}", flush=True)
    if two_qubit_gates > DEEP_CIRCUIT_WARNING:
        print(f"Warning: {two_qubit_gates} two-qubit gates may erase the phase peaks "
              "on current hardware.", flush=True)
    if args.prepare_only:
        return

    sampler = Sampler(mode=backend)
    job = sampler.run([isa_circuit], shots=args.shots)
    print(f"Job ID: {job.job_id()}", flush=True)
    counts = job.result()[0].data[PHASE_REGISTER].get_counts()
    sorted_counts = sorted(counts.items(), key=lambda item: -item[1])
    for bitstring, count in sorted_counts[:DISPLAY_OUTCOMES]:
        print(f"{bitstring}: {count:4d}  phase={int(bitstring, 2) / (2**width):.5f}")
    if len(sorted_counts) > DISPLAY_OUTCOMES:
        print(f"... {len(sorted_counts) - DISPLAY_OUTCOMES} more outcomes")
    peaks = significant_phase_counts(counts, args.shots, width)
    print(f"Repeated phase outcomes: {len(peaks)} "
          f"(minimum {phase_peak_minimum(args.shots, width)} counts each)")
    factors = factors_from_counts(peaks, args.n, args.a, args.control_qubits)
    if factors is None:
        print("No reliable factors recovered from this job. Inspect the phase distribution "
              "and circuit depth before another hardware run.")
        raise SystemExit(1)
    print(f"Factors: {factors[0]} × {factors[1]} = {args.n}")


if __name__ == "__main__":
    main()
