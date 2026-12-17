"""Pass-through replacement for numba.jit so the PROSAIL core runs with numpy/scipy only.

The original FourSAIL kernels are plain numeric Python; numba is an optional
speed-up. Forward runs take ~2 ms per spectrum without it, which is fast enough
for interactive simulation and LUT generation on a CPU-only machine.
"""


def jit(*args, **kwargs):
    if len(args) == 1 and callable(args[0]) and not kwargs:
        return args[0]
    return lambda f: f


njit = jit
