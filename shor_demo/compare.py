"""Compare the three circuit families on the same offline IBM snapshot."""

import argparse

from qiskit_ibm_runtime.fake_provider import FakeKingston

from .algorithm import control_qubits, validate_inputs, work_qubits
from .compiled15 import prepare_compiled15
from .compiled21 import prepare_compiled21
from .hardware import prepare_for_backend


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Shor circuit resources on FakeKingston")
    parser.add_argument("--n", "--N", dest="n", type=int, default=21)
    parser.add_argument("--a", type=int, default=2)
    parser.add_argument("--control-qubits", type=int, default=6)
    parser.add_argument("--work-qubits", type=int)
    args = parser.parse_args()

    try:
        validate_inputs(args.n, args.a)
        control_qubits(args.n, args.control_qubits)
        work_qubits(args.n, args.work_qubits)
    except ValueError as error:
        parser.error(str(error))

    backend = FakeKingston()
    variants = (
        ("dedicated15", prepare_compiled15(backend), 12),
        ("dedicated21", prepare_compiled21(backend), 5),
        ("generic", prepare_for_backend(backend, args.n, args.a,
                                        args.control_qubits, args.work_qubits),
         control_qubits(args.n, args.control_qubits) + work_qubits(args.n, args.work_qubits)),
    )
    print("FakeKingston snapshot; current physical backend may differ")
    print(f"Generic parameters: N={args.n}, a={args.a}, "
          f"control={control_qubits(args.n, args.control_qubits)}, "
          f"work={work_qubits(args.n, args.work_qubits)}")
    print(f"{'variant':<13} {'qubits':>6} {'depth':>8} {'2q depth':>9} {'2q gates':>9}")
    for name, circuit, qubits in variants:
        two_qubit = lambda inst: inst.operation.num_qubits == 2
        print(f"{name:<13} {qubits:>6} {circuit.depth():>8} "
              f"{circuit.depth(two_qubit):>9} {circuit.size(two_qubit):>9}")


if __name__ == "__main__":
    main()
