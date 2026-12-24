#!/bin/bash
# functions.sh FILE REGEX [LINES]: show the code of the functions whose (mangled) name matches, for BMW libraries with names
f=$1; nm -DS "$f" | grep -E " [TW] ($2)$" | while read -r a s t n; do
  echo "## $(c++filt "$n")"
  gdb-multiarch -q -batch -ex "file $f" -ex "disassemble 0x$a,+0x$s" 2>&1 | grep '^ ' | sed -E 's/^ +0x0*//; s/<[^>]*>:\t/ /; s/@ 0x[0-9a-f]+ //; s/^([0-9a-f]+) +<\+[0-9]+>:/\1/' | c++filt | cut -c1-140 | head -"${3:-120}"
done
