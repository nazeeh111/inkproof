# Registration can explain away a difference

The discrete [translation comparison](translation.md) used shifts taken directly from the fitting grid. In this follow-up the input instead moved continuously within ±1.5 pixels along each axis. A spatial interpolator generated the displaced development crops. A differentiable renderer used a different interpolation model to fit them.

| Method | Strict pair errors out of 1,760 |
| --- | ---: |
| Fixed registration | 158 |
| Shared translation on a 5 × 5 grid | 43 |
| Separate translation grids | 47 |
| Continuous shared translation | **40** |
| Continuous shared translation, blur and gain | 57 |
| Separate continuous translation, blur and gain | 64 |

The continuous translation model gained three cases over the shared grid. Letting it also choose blur and ink gain lost 17 cases. Allowing independent full fits lost 24. Thirty-seven of the 40 errors of the simplest continuous fit came from Barlow Medium. This is evidence for a failure mode and a reason to limit the fit. Five development faces and reused synthetic scans cannot establish how frequent this effect is in other documents.

## Fit

Let G be the Fourier transform of a template in a 24 × 24 window. For vertical and horizontal shifts y, x, blur variance v and log gain g, use

$$
R(f_y,f_x) = G(f_y,f_x)\exp\left[-2\pi i(y f_y + x f_x)-2\pi^2v(f_y^2+f_x^2)+g\right].
$$

Each derivative is the complex raster multiplied by its corresponding coefficient in the exponent. A central difference with a step of 1e−6 agreed with the analytic derivatives to less than 4e−10 maximum absolute error on the seeded check. Ten damped Gauss–Newton iterations propose bounded updates, accepting only improvements. The criterion is squared spectral residual including the Nyquist component. It approximates a padded blur and translation, with periodic boundary assumptions. In a shared fit, the template is the midpoint of the two candidates. Their individual residuals are then compared at the same fitted parameters.

The comparison uses known labels for the other eight digits to select the nearest available font. It has no segmentation challenge. The deployed verifier uses discrete source registration, held-out examples and fixed perturbation checks. This separate experiment does not tune the deployed model.

See the [question and design](inverse-plan.md), [executable code](inverse.py) and [per-family counts](inverse.json). From the repository root run `python docs/research/inverse.py`. A tie is counted as a failure. No held-out document is read.
