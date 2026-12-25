#!/bin/bash
# rulează un script al meu cu python -I (dosarul scripturilor pus explicit în cale)
f="$1"; shift
exec python3 -I -c "import sys; sys.path.insert(0,'<lucru>/s_vanator/lucru'); sys.argv=['$f']+sys.argv[1:]; exec(compile(open('<lucru>/s_vanator/lucru/$f').read(),'$f','exec'))" "$@"
