from __future__ import annotations

import array
import base64
import ctypes
import re
import sys
from contextlib import contextmanager, nullcontext

import pytest

import pybase64

from . import utils

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Generator
    from typing import Any, Literal

# three positional arg 's', 'altchars', 'validate'
DECODE_FUNCTIONS = ["b64decode", "b64decode_as_bytearray"]
# two positional arg 's' and 'altchars'
ENCODE_FUNCTIONS = ["b64encode", "b64encode_as_string"]
# single positional arg 's'
HELPER_FUNCTIONS = [
    "encodebytes",
    "decodebytes",
    "standard_b64decode",
    "standard_b64encode",
    "urlsafe_b64decode",
    "urlsafe_b64encode",
]
PADDED_FUNCTIONS = DECODE_FUNCTIONS + ENCODE_FUNCTIONS + ["urlsafe_b64decode", "urlsafe_b64encode"]
ALTCHARS_FUNCTIONS = DECODE_FUNCTIONS + ENCODE_FUNCTIONS
ALL_FUNCTIONS = DECODE_FUNCTIONS + ENCODE_FUNCTIONS + HELPER_FUNCTIONS


class _InvalidType:
    pass


def run_ref(
    function: str,
    *args: Any,
    **kwargs: Any,
) -> tuple[None, type[BaseException], str] | tuple[bytes, None, str]:
    function = {"b64decode_as_bytearray": "b64decode", "b64encode_as_string": "b64encode"}.get(
        function,
        function,
    )
    fn = getattr(base64, function)
    try:
        return fn(*args, **kwargs), None, ""
    except BaseException as e:  # noqa: BLE001
        return None, type(e), str(e)


@contextmanager
def mv_cast(s: bytes, format_: Literal["B"], shape: tuple[int, ...]) -> Generator[Any, None, None]:
    with memoryview(s) as mv, mv.cast(format_, shape) as _s:
        yield _s


@contextmanager
def mv_slice_step2(s: bytes) -> Generator[Any, None, None]:
    with memoryview(s) as mv, mv[::2] as _s:
        yield _s


@contextmanager
def str_ascii_needs_conversion(s: bytes) -> Generator[Any, None, None]:
    if not hasattr(ctypes, "pythonapi"):
        pytest.skip(reason="ctypes.pythonapi not available")
    dec_ref = ctypes.pythonapi.Py_DecRef
    dec_ref.argtypes = [ctypes.c_void_p]
    unicode_new = ctypes.pythonapi.PyUnicode_New
    unicode_new.restype = ctypes.c_void_p
    unicode_new.argtypes = [ctypes.c_ssize_t, ctypes.c_uint32]
    unicode_copy = ctypes.pythonapi.PyUnicode_CopyCharacters
    unicode_copy.restype = ctypes.c_ssize_t
    unicode_copy.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ssize_t,
        ctypes.py_object,
        ctypes.c_ssize_t,
        ctypes.c_ssize_t,
    ]
    ascii_str = s.decode("ascii")
    result_ = unicode_new(len(s), 255)
    len_ = unicode_copy(result_, 0, ascii_str, 0, len(ascii_str))
    assert len_ == len(ascii_str)
    result = ctypes.cast(result_, ctypes.py_object).value
    assert result == ascii_str
    assert not result.isascii()
    yield result
    dec_ref(result_)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_no_args(function: str) -> None:
    fn = getattr(pybase64, function)
    with pytest.raises(TypeError):
        fn()


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_s(function: str) -> None:
    fn = getattr(pybase64, function)
    assert len(fn(b"")) == 0
    assert len(fn(s=b"")) == 0


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_s_twice(function: str) -> None:
    fn = getattr(pybase64, function)
    with pytest.raises(TypeError):
        fn(b"", s=b"")


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
@pytest.mark.parametrize(
    "make_s",
    [
        lambda: nullcontext(None),
        lambda: nullcontext(_InvalidType()),
        lambda: nullcontext(42),
        lambda: nullcontext(42.0),
        lambda: nullcontext("€€€€"),
        lambda: nullcontext(b"Zm9v"),
        lambda: nullcontext("Zm9v"),
        lambda: nullcontext("Zm9v\x80"),
        lambda: nullcontext(bytearray(b"Zm9v")),
        lambda: memoryview(b"Zm9v"),
        lambda: mv_slice_step2(b"ZZmm99vv"),
        lambda: nullcontext(array.array("B", b"Zm9v")),
        lambda: nullcontext(array.array("i", [0, 1, 2, 3])),
        lambda: mv_cast(b"Zm9v", "B", (2, 2)),
        lambda: str_ascii_needs_conversion(b"Zm9v"),
    ],
)
def test_s_type(function: str, make_s: Any) -> None:
    with make_s() as s:
        fn = getattr(pybase64, function)
        result_ref, error_type, error_message = run_ref(function, s)
        if sys.implementation.name != "cpython" and not getattr(s, "c_contiguous", True):
            if function == "decodebytes":
                result_ref = None
                error_type = TypeError
            if sys.version_info < (3, 11) and "encode" in function:
                result_ref = None
                error_type = BufferError
        if result_ref is not None:
            result = fn(s)
            result = result.encode("utf-8") if isinstance(result, str) else bytes(result)
            assert result_ref == result
        else:
            match_kwargs: dict[str, str] = {}
            if sys.implementation.name == "cpython":
                match_kwargs = {"match": re.escape(error_message)}
            with pytest.raises(error_type, **match_kwargs):  # type: ignore[call-overload]
                fn(s)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_unknown_kwarg(function: str) -> None:
    fn = getattr(pybase64, function)
    with pytest.raises(TypeError):
        fn(b"", unknown=True)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_altchars(function: str) -> None:
    fn = getattr(pybase64, function)
    if function in ALTCHARS_FUNCTIONS:
        assert len(fn(b"", b"+/")) == 0
        assert len(fn(b"", altchars=b"+/")) == 0
    else:
        with pytest.raises(TypeError):
            fn(b"", b"+/")
        with pytest.raises(TypeError):
            fn(b"", altchars=b"+/")


@pytest.mark.parametrize("function", ALTCHARS_FUNCTIONS)
def test_altchars_twice(function: str) -> None:
    fn = getattr(pybase64, function)
    with pytest.raises(TypeError):
        fn(b"", b"+/", altchars=b"+/")


def relaxed_input(altchars: Any) -> Any:
    try:
        if isinstance(altchars, str):
            return altchars.encode("ascii")
        with memoryview(altchars) as mv:
            return mv.tobytes()
    except:  # noqa: E722
        return altchars


@pytest.mark.parametrize("function", ALTCHARS_FUNCTIONS)
@pytest.mark.parametrize(
    "make_altchars",
    [
        lambda: nullcontext(None),
        lambda: nullcontext(_InvalidType()),
        lambda: nullcontext(42),
        lambda: nullcontext(42.0),
        lambda: nullcontext(b""),
        lambda: nullcontext(b"-"),
        lambda: nullcontext(b"-__"),
        lambda: nullcontext("€€"),
        lambda: nullcontext(b"/+"),
        lambda: nullcontext("/+"),
        lambda: nullcontext(bytearray(b"/+")),
        lambda: memoryview(b"/+"),
        lambda: mv_slice_step2(b"/ + "),
        lambda: nullcontext(array.array("B", b"/+")),
        lambda: nullcontext(array.array("h", [9])),
        lambda: mv_cast(b"/+", "B", (1, 2)),
        lambda: str_ascii_needs_conversion(b"/+"),
    ],
)
def test_altchars_type(function: str, make_altchars: Any) -> None:
    with make_altchars() as altchars:
        fn = getattr(pybase64, function)
        s = b"Zm9v"
        result_ref, error_type, error_message = run_ref(function, s, relaxed_input(altchars))
        if error_message in {
            "can't concat str to bytes",
            "a bytes-like object is required, not 'str'",
            "cannot convert a (unicode) str object to bytes",
            "expected a bytes-like object, str found",
        }:
            error_type = ValueError
            error_message = "string argument should contain only ASCII characters"
        if error_type is AssertionError:
            error_type = ValueError
        if result_ref is not None:
            result = fn(s, altchars)
            result = result.encode("utf-8") if isinstance(result, str) else bytes(result)
            assert result_ref == result
        else:
            match_kwargs: dict[str, str] = {}
            if sys.version_info[:2] >= (3, 12):
                match_kwargs = {"match": re.escape(error_message)}
            with pytest.raises(error_type, **match_kwargs):  # type: ignore[call-overload]
                fn(s, altchars)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_validate(function: str) -> None:
    fn = getattr(pybase64, function)
    if function in DECODE_FUNCTIONS:
        assert len(fn(b"", b"+/", True)) == 0
        assert len(fn(b"", validate=True)) == 0
        with pytest.raises(TypeError):
            fn(b"", b"+/", True, True)
    else:
        with pytest.raises(TypeError):
            fn(b"", b"+/", True)
        with pytest.raises(TypeError):
            fn(b"", validate=True)


@pytest.mark.parametrize("function", DECODE_FUNCTIONS)
def test_validate_twice(function: str) -> None:
    fn = getattr(pybase64, function)
    with pytest.raises(TypeError):
        fn(b"", b"+/", True, validate=True)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_padded_kwarg(function: str) -> None:
    fn = getattr(pybase64, function)
    if function in PADDED_FUNCTIONS:
        assert len(fn(b"", padded=False)) == 0
    else:
        with pytest.raises(TypeError):
            fn(b"", padded=False)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_wrapcol_kwarg(function: str) -> None:
    fn = getattr(pybase64, function)
    if function in ENCODE_FUNCTIONS:
        assert len(fn(b"", wrapcol=0)) == 0
        with pytest.raises(ValueError, match="wrapcol must be >= 0"):
            fn(b"", wrapcol=-1)
        with pytest.raises(TypeError):
            fn(b"", wrapcol="bad-type")
    else:
        with pytest.raises(TypeError):
            fn(b"", wrapcol=0)


@pytest.mark.parametrize("function", ALL_FUNCTIONS)
def test_ignorechars_kwarg(function: str) -> None:
    fn = getattr(pybase64, function)
    if function in DECODE_FUNCTIONS:
        assert len(fn(b"", ignorechars=b"")) == 0
    else:
        with pytest.raises(TypeError):
            fn(b"", ignorechars=b"")


@pytest.mark.parametrize("function", DECODE_FUNCTIONS)
@pytest.mark.parametrize(
    "make_ignorechars",
    [
        lambda: nullcontext(None),
        lambda: nullcontext(_InvalidType()),
        lambda: nullcontext(42),
        lambda: nullcontext(42.0),
        lambda: nullcontext("€€€€"),
        lambda: nullcontext("\n"),
        lambda: nullcontext("\n\x80"),
        lambda: nullcontext(b"\n"),
        lambda: nullcontext(bytearray(b"\n")),
        lambda: memoryview(b"\n"),
        lambda: mv_slice_step2(b"\r \n "),
        lambda: nullcontext(array.array("B", b"\n")),
        lambda: nullcontext(array.array("i", [ord("\n")])),
        lambda: mv_cast(b"\n\r\t ", "B", (2, 2)),
    ],
)
def test_ignorechars_type(function: str, make_ignorechars: Any) -> None:
    with make_ignorechars() as ignorechars:
        fn = getattr(pybase64, function)
        s = b"Zm\n9v"
        error_type: type[BaseException] | None
        if sys.version_info >= (3, 15):
            _, error_type, error_message = run_ref(function, s, ignorechars=ignorechars)
        elif (
            sys.version_info < (3, 11)
            and sys.implementation.name == "pypy"
            and not getattr(ignorechars, "c_contiguous", True)
        ):
            error_type, error_message = BufferError, ""
        else:
            # ignorechars accepts the same types as b64encode 's'
            _, error_type, error_message = run_ref("b64encode", ignorechars)
        if error_type is None:
            result = bytes(fn(s, ignorechars=ignorechars))
            assert result == b"foo"
        else:
            match_kwargs: dict[str, str] = {}
            if sys.implementation.name == "cpython":
                match_kwargs = {"match": re.escape(error_message)}
            with pytest.raises(error_type, **match_kwargs):  # type: ignore[call-overload]
                fn(s, ignorechars=ignorechars)


@pytest.mark.parametrize("function", DECODE_FUNCTIONS)
def test_ignorechars_invalid(function: str) -> None:
    fn = getattr(pybase64, function)
    msg = re.escape("validate must be True or unspecified when ignorechars is specified")
    with pytest.raises(ValueError, match=msg):
        fn(b"", validate=False, ignorechars=b"")


@pytest.mark.skipif(not utils.has_extension, reason="needs C-extension")
def test_set_simd_path() -> None:
    with pytest.raises(TypeError):
        pybase64._set_simd_path(None)  # type: ignore[arg-type,attr-defined]
    with pytest.raises(LookupError):
        pybase64._set_simd_path("dummy-implementation")  # type: ignore[attr-defined]
