#!/bin/bash
# MDR — سكربت تشغيل
set -u

build_libs() {
  echo "════ بناء مكتبات الجسور ════"
  mkdir -p /tmp/mdrlibs
  if command -v gcc >/dev/null 2>&1; then
    gcc -shared -fPIC -O2 examples/lib/math_c.c -o /tmp/mdrlibs/libmath_c.so \
      && echo "  ✅ C"
  else echo "  ⚠️  gcc غير مثبت — جسر C سيتخطى"; fi
  if command -v rustc >/dev/null 2>&1; then
    rustc --crate-type cdylib -O examples/lib/math_rust.rs -o /tmp/mdrlibs/libmath_rust.so 2>/dev/null \
      && echo "  ✅ Rust"
  else echo "  ⚠️  rustc غير مثبت — جسر Rust سيتخطى"; fi
  if command -v go >/dev/null 2>&1; then
    (cd examples/lib && go build -buildmode=c-shared -o /tmp/mdrlibs/libmath_go.so math_go.go) \
      && echo "  ✅ Go"
  else echo "  ⚠️  go غير مثبت — جسر Go سيتخطى"; fi
}

LIBARGS() {
  echo "--lib=C:/tmp/mdrlibs/libmath_c.so --lib=Rust:/tmp/mdrlibs/libmath_rust.so --lib=Go:/tmp/mdrlibs/libmath_go.so"
}

case "${1:-}" in
  test)
    python3 tests/run_all.py
    ;;
  check)
    shift
    python3 mdr_tools.py check "$@"
    ;;
  tools)
    python3 mdr_tools.py
    ;;
  all)
    build_libs
    echo ""
    echo "════ كل الأمثلة ════"
    for f in examples/hello.mdr examples/contracts.mdr examples/history.mdr examples/par.mdr examples/bridges.mdr examples/full-stack.mdr examples/include_demo.mdr examples/match_demo.mdr examples/db_demo.mdr examples/bytecode_demo.mdr examples/types_demo.mdr; do
      echo ""
      echo "── $f ──"
      python3 mdr.py "$f" --quiet
    done
    echo ""
    echo "── examples/multi-lang.mdr ──"
    python3 mdr.py examples/multi-lang.mdr --quiet $(LIBARGS)
    ;;
  libs)
    build_libs
    ;;
  *)
    python3 mdr.py "$@"
    ;;
esac
