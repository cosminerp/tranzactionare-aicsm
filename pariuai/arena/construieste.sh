#!/bin/bash
# Bibliotecile motorului, din motor.c: Linux (gcc) și Windows (zig cc, din pachetul pip „ziglang”; ZIG=calea lui). Fiecare poartă amprenta sursei: dacă motor.c se schimbă și ele nu, nu se mai încarcă.
cd "$(dirname "$0")" && mkdir -p bin
S=-DSURSA=0x$(tr -d '\r' < motor.c | sha256sum | cut -c1-8)
gcc -O3 -march=x86-64-v3 -ffp-contract=fast $S -shared -fPIC motor.c -o bin/motor_avx2.so -lm
gcc -O3 -msse2 -Wno-psabi $S -shared -fPIC motor.c -o bin/motor_sse2.so -lm
if [ -x "$ZIG" ]; then
  "$ZIG" cc -target x86_64-windows-gnu -O3 -mcpu=x86_64_v3 -ffp-contract=fast $S -shared -s -o bin/motor_avx2.dll motor.c
  "$ZIG" cc -target x86_64-windows-gnu -O3 -mcpu=x86_64 -Wno-psabi $S -shared -s -o bin/motor_sse2.dll motor.c
  rm -f bin/*.pdb bin/*.lib
fi
sha256sum bin/*
