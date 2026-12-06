import asyncio
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel

# Create backend, feature map, kernel, and QSVM
be = LocalSimulatorBackend(num_qubits=5, shots=256)
fm = AngleEncodingMap(num_qubits=5)
k = QuantumKernelEstimator(feature_map=fm, backend=be, shots=256)
qsvm = QSVMModel(kernel=k, feature_map=fm, C=1.0)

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

print('Training QSVM...')
qsvm.train(X_train, y_train)
print(f'Trained: {qsvm.is_trained}')
print(f'Support vectors: {len(qsvm.support_vectors)}')
print(f'Classes: {qsvm.classes}')
print(f'Conditioning: {qsvm.conditioning_diagnostics}')

# Test prediction
print('Testing prediction...')
for x in X_train:
    result = asyncio.run(qsvm.predict(x))
    print(f'  {x[:3]}... -> class={result["predicted_class"]}, confidence={result["confidence"]:.4f}')

# Test new points
test_points = [
    [0.15, 0.25, 0.35, 0.45, 0.55],
    [0.75, 0.65, 0.55, 0.45, 0.35],
]
for x in test_points:
    result = asyncio.run(qsvm.predict(x))
    print(f'  {x[:3]}... -> class={result["predicted_class"]}, confidence={result["confidence"]:.4f}')
