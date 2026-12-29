# SPDX-FileCopyrightText: 2026 Daniel Lemire <daniel@lemire.me>
# SPDX-FileCopyrightText: 2026 Matthieu Darbois <mayeut@users.noreply.github.com>
#
# SPDX-License-Identifier: Apache-2.0 OR MIT
#
# This file is derived work of https://github.com/simdutf/fastpybase64/blob/v0.3.0/tests/test_base64.py

import base64
import random
import warnings
from contextlib import nullcontext
from typing import NotRequired, Protocol, Self, TypedDict, Unpack, cast

import pybase64

try:
    import tqdm  # type: ignore[import-untyped]
except ImportError:
    tqdm = None


class DecodeArgs(TypedDict):
    altchars: NotRequired[bytes]
    ignorechars: NotRequired[bytes]
    padded: NotRequired[bool]
    canonical: NotRequired[bool]
    validate: NotRequired[bool]


class ProgressBar(Protocol):
    def update(self) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(self, *args: object, **kwargs: object) -> None: ...


def progress_bar() -> ProgressBar:
    if tqdm:
        return cast("ProgressBar", tqdm.tqdm())

    class FakeProgress:
        def update(self) -> None:
            pass

    return cast("ProgressBar", nullcontext(FakeProgress()))


def build_all_kwargs() -> list[DecodeArgs]:
    result: list[DecodeArgs] = []
    ignorechars_choices = {
        True: (None,),
        False: (None, b"", b" \t\f\r\n"),
    }
    for altchars in (None, b"-_", b",;"):
        for validate in (True, False):
            for ignorechars in ignorechars_choices[validate]:
                for padded in (True, False):
                    for canonical in (True, False):
                        kwargs: DecodeArgs = {}
                        if altchars:
                            kwargs["altchars"] = altchars
                        if validate:
                            kwargs["validate"] = validate
                        if ignorechars is not None:
                            kwargs["ignorechars"] = ignorechars
                        if not padded:
                            kwargs["padded"] = padded
                        if canonical:
                            kwargs["canonical"] = canonical
                        result.append(kwargs)
    return result


ALL_KWARGS = build_all_kwargs()
BYTES_ALPHABET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
BYTES_OTHERS = b"/+-_,; \n=\xff"


def check_one(s: bytes, **kwargs: Unpack[DecodeArgs]) -> None:
    try:
        ref_result = base64.b64decode(s, **kwargs)
    except BaseException:  # noqa: BLE001
        ref_result = None
    try:
        pybase64_result = pybase64.b64decode(s, **kwargs)
    except BaseException:  # noqa: BLE001
        pybase64_result = None
    if ref_result != pybase64_result:
        msg = f"{ref_result!r} != {pybase64_result!r} for {s!r} with {kwargs}"
        raise ValueError(msg)


def check(s: bytes) -> None:
    for kwargs in ALL_KWARGS:
        check_one(s, **kwargs)


def mutate(rng: random.Random, s: bytes) -> bytes:
    data = bytearray(s)
    for _ in range(rng.randint(1, 4)):
        op = rng.randrange(4)
        pos_start = {
            0: 0,
            1: max(0, len(data) - 4),
        }[rng.randint(0, 1)]
        pos = rng.randint(pos_start, len(data))
        if op == 0:
            data.insert(pos, rng.choice(BYTES_OTHERS))
        elif op == 1 and data:
            del data[min(pos, len(data) - 1)]
        elif op == 2 and data:
            data[min(pos, len(data) - 1)] = rng.choice(BYTES_OTHERS)
        else:
            data[pos:pos] = b"=" * rng.randint(1, 3)
    return bytes(data)


def main() -> None:
    warnings.filterwarnings("ignore")
    seed = 42
    rng = random.Random(seed)  # noqa: S311
    # check all possible values for len 0, 1 and 2
    with progress_bar() as pbar:
        check(b"")
        pbar.update()
        for i in range(256):
            check(bytes([i]))
            pbar.update()
            for j in range(256):
                check(bytes([i, j]))
                pbar.update()
        # random for the rest
        while True:
            length = rng.randint(3, 32)
            # start with data from the base alphabet
            data = bytes(rng.choice(BYTES_ALPHABET) for _ in range(length))
            check(data)
            pbar.update()
            for i in range(32, 128):
                data_p1 = data + bytes([i])
                check(data_p1)
                pbar.update()
                for j in range(32, 128):
                    check(data_p1 + bytes([j]))
                    pbar.update()
            for _ in range(2048):
                data_ = mutate(rng, data)
                check(data_)
                pbar.update()


if __name__ == "__main__":
    main()
