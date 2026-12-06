import asyncio
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel

# Training data (simple 2-class problem)
X_train = [
    [0.1, 0.2, 0.3, 0.4, 0.5],
    [0.2, 0.3, 0.4, 0.5, 0.6],
    [0.3, 0.4, 0.5, 0.6, 0.7],
    [0.8, 0.7, 0.6, 0.5, 0.4],
    [0.7, 0.6, 0.5, 0.4, 0.3],
    [0.6, 0.5, 0.4, 0.3, 0.2],
]
y_train = [0, 0, 0, 1, 1, 1]

# Test with different backends
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend

backends = [
    ("LocalSimulator", LocalSimulatorBackend(num_qubits=5, shots=256)),
    ("QiskitAer", QiskitAerBackend()),
    ("PennyLane", PennyLaneBackend()),
]

for name, be in backends:
    if not be.is_available():
        print(f'{name}: NOT AVAILABLE')
        continue
    print(f'\n=== Testing with {name} ===')
    try:
        fm = AngleEncodingMap(num_qubits=5)
        k = QuantumKernelEstimator(feature_map=fm, backend=be, shots=256)
        qsvm = QSVMModel(kernel=k, feature_map=fm, C=1.0)
        
        print('Training QSVM...')
        qsvm.train(X_train, y_train)
        print(f'Trained: {qsvm.is_trained}, Support vectors: {len(qsvm.support_vectors)}')
        
        print('Testing prediction...')
        for x in X_train[:2]:
            result = asyncio.run(qsvm.predict(x))
            print(f'  {x[:3]}... -> class={result["predicted_class"]}, confidence={result["confidence"]:.4f}')
    except Exception as e:
        print(f'ERROR: {e}')
