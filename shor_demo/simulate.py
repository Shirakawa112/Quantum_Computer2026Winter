"""Run the same order-finding circuit through the Aer SamplerV2 interface."""

import argparse

from qiskit import transpile
from qiskit_aer import AerSimulator
from qiskit_aer.primitives import SamplerV2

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


def run_simulation(
    n: int = DEFAULT_N, a: int = DEFAULT_A, shots: int = 1024, seed: int = 42,
    phase_qubits: int | None = None,
    target_qubits: int | None = None,
) -> tuple[dict[str, int], tuple[int, int] | None]:
    validate_inputs(n, a)
    if shots < 1:
        raise ValueError("shots must be positive")
    circuit = build_order_finding_circuit(n, a, phase_qubits, target_qubits)
    backend = AerSimulator()
    isa_circuit = transpile(circuit, backend, optimization_level=2)
    sampler = SamplerV2.from_backend(backend, seed=seed)
    result = sampler.run([isa_circuit], shots=shots).result()[0]
    counts = result.data[PHASE_REGISTER].get_counts()
    return counts, factors_from_counts(counts, n, a, phase_qubits)


def main() -> None:
    parser = argparse.ArgumentParser(description="Small-number Shor order finding on Qiskit Aer")
    parser.add_argument("--n", "--N", dest="n", type=int, default=DEFAULT_N,
                        help="number to factor (default: 15)")
    parser.add_argument("--a", type=int, default=DEFAULT_A, help="coprime base (default: 2)")
    parser.add_argument("--shots", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--control-qubits", type=int, help="phase qubits (default: twice target width)")
    parser.add_argument("--work-qubits", type=int, help="work qubits (default: minimum for N)")
    args = parser.parse_args()

    try:
        counts, factors = run_simulation(args.n, args.a, args.shots, args.seed,
                                         args.control_qubits, args.work_qubits)
    except ValueError as error:
        parser.error(str(error))
    width = control_qubits(args.n, args.control_qubits)
    work_width = work_qubits(args.n, args.work_qubits)
    print(f"N={args.n}, a={args.a}, control qubits={width}, "
          f"work qubits={work_width}, total={width + work_width}, shots={args.shots}")
    for bitstring, count in sorted(counts.items(), key=lambda item: -item[1]):
        print(f"{bitstring}: {count:4d}  phase={int(bitstring, 2) / (2**width):.5f}")
    if factors is None:
        print("No factors recovered; increase --shots or try a different seed.")
        raise SystemExit(1)
    print(f"Factors: {factors[0]} × {factors[1]} = {args.n}")


if __name__ == "__main__":
    main()
