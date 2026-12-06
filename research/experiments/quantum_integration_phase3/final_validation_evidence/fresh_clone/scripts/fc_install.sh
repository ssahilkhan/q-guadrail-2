#!/bin/bash
SP=$(pwd -W); BASE=$(grep '^home' venv_all/pyvenv.cfg | sed 's/home = //'); PYB="$BASE/python.exe"
CL="$SP/fresh_clone/q-guardian"
for v in lite all; do
  "$PYB" -m venv "$SP/fresh_clone/venv_$v" || exit 1
  EXTRA="dev,quantum"; [ $v = all ] && EXTRA="dev,quantum-all"
  "$SP/fresh_clone/venv_$v/Scripts/python.exe" -m pip install --quiet --disable-pip-version-check -e "$CL[$EXTRA]" > "$SP/fresh_clone/install_$v.log" 2>&1; echo "install $v exit $?" >> "$SP/fresh_clone/install_status.txt"
  "$SP/fresh_clone/venv_$v/Scripts/python.exe" -m pip check >> "$SP/fresh_clone/install_status.txt" 2>&1
done
echo ALLDONE >> "$SP/fresh_clone/install_status.txt"
