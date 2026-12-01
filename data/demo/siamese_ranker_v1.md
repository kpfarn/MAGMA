# Walk-forward Siamese RankNet screen

Protocol `siamese-pairwise-ranker-v1`; 122 out-of-sample folds after 24 online warm-up folds; top 20 long-only.
Architecture: shared MLP encoder (7 rank features → 16 tanh units → scalar score), pairwise logistic loss. The same encoder scores both names in each training pair.
Online schedule: 4 epochs per warm-up fold, then predict before updating 2 epochs on the completed current fold; 512 sampled within-fold pairs/update.
No CUDA/PyTorch dependency: the network has a small parameter count and is trained with NumPy on CPU.
Inputs are saved point-in-time percentile scores; labels are subsequent 21-session returns. Costs: 10/25 bps.

| Split | Folds | Siamese CAGR | Sharpe | Rank IC | Pair accuracy | Δ vs 6–1/mo (95% CI) | p+ |
|---|---:|---:|---:|---:|---:|---:|---:|
| development | 65 | +9.63% | +0.54 | -0.033 | 0.489 | -0.52% ([-1.19%, +0.17%]) | 0.887 |
| validation | 24 | -15.85% | -0.94 | -0.037 | 0.486 | -1.92% ([-2.84%, -1.20%]) | 0.991 |
| holdout | 33 | +21.98% | +0.88 | +0.012 | 0.504 | -0.75% ([-2.04%, +0.35%]) | 0.833 |
| all | 122 | +7.12% | +0.42 | -0.022 | 0.492 | -0.86% ([-1.39%, -0.35%]) | 0.993 |

## Validity readout

This is a prequential screen: each prediction uses only earlier completed 21-session labels, then the model updates after the current label matures. Development metrics are training-period diagnostics; validation is the main historical generalization check. The historical holdout has been inspected by prior research and is not a new blind test.

The test asks whether a shared nonlinear ranking function over existing scores improves a costed top-20 portfolio. A positive rank metric alone is not success; incremental net returns must also be positive in validation and later confirmed prospectively.

Generated files: `data/demo/siamese_ranker_v1.json`, `data/demo/siamese_ranker_v1.md`.
